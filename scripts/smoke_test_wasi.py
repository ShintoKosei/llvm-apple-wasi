#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Cloud `wasmtime` end-to-end smoke test for `llvm-apple-wasi` artifacts.

Zero Apple SDK files are used:
  1. Verifies WebAssembly magic (`\\x00asm`) and `--version` on every `.wasm` binary.
  2. Compiles standalone C (`hello.c`) and Objective-C (`objc_unit.m`) sources to
     `arm64-apple-ios16.0` Mach-O objects (`.o`) via `clang-apple.wasm -c` (proving
     in-process `-cc1` and integrated assembler with zero `fork`/`posix_spawn`).
  3. Archives and inspects objects with `llvm-ar.wasm`, `llvm-lipo.wasm`, and `llvm-strip.wasm`.
  4. Links an ARM64 Mach-O executable via `ld64-lld.wasm` against a minimal synthetic
     open-text `.tbd` stub (no Apple SDK files).
  5. If `apple-cross-core.wasm` is present in the dist directory, runs `version` and
     `codesign <target> --identifier ...` on the linked ARM64 Mach-O executable and asserts `LC_CODE_SIGNATURE`.
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

MH_MAGIC_64 = 0xFEEDFACF
CPU_TYPE_ARM64 = 0x0100000C
MH_OBJECT = 0x1
MH_EXECUTE = 0x2
LC_CODE_SIGNATURE = 0x1D


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(cmd), flush=True)
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    if proc.stdout:
        print(proc.stdout.strip(), flush=True)
    if proc.stderr:
        print(proc.stderr.strip(), file=sys.stderr, flush=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed (rc={proc.returncode}): {' '.join(cmd)}")
    return proc


def _inspect_macho64(path: Path) -> tuple[int, int, list[int]]:
    data = path.read_bytes()
    if len(data) < 32:
        raise AssertionError(f"Mach-O too small: {path} ({len(data)} bytes)")
    magic, cputype, _cpusubtype, filetype, ncmds = struct.unpack_from("<IIIII", data, 0)
    if magic != MH_MAGIC_64:
        raise AssertionError(f"Expected MH_MAGIC_64 in {path}, got 0x{magic:08x}")
    cmds: list[int] = []
    pos = 32
    for _ in range(ncmds):
        if pos + 8 > len(data):
            break
        cmd, cmdsize = struct.unpack_from("<II", data, pos)
        if cmdsize < 8:
            break
        cmds.append(cmd)
        pos += cmdsize
    return cputype, filetype, cmds


def _wasmtime_base(wasmtime_bin: str, work_dir: Path, wasm_path: Path, *, argv0: str = "") -> list[str]:
    cmd = [wasmtime_bin, "--dir", f"{work_dir}::."]
    if argv0:
        cmd.extend(["--argv0", argv0])
    cmd.append(str(wasm_path))
    return cmd


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print("Usage: smoke_test_wasi.py <dist_dir>", file=sys.stderr)
        return 2

    dist_dir = Path(args[0]).resolve()
    wasmtime_bin = shutil.which("wasmtime")
    if not wasmtime_bin:
        raise RuntimeError("wasmtime CLI not found on PATH")

    required_wasms = (
        "clang-apple.wasm",
        "ld64-lld.wasm",
        "llvm-ar.wasm",
        "llvm-lipo.wasm",
        "llvm-strip.wasm",
    )
    for name in required_wasms:
        p = dist_dir / name
        if not p.is_file():
            raise FileNotFoundError(f"Missing required WASI binary: {p}")
        if p.read_bytes()[:4] != b"\x00asm":
            raise AssertionError(f"Invalid WebAssembly magic in {p}")

    headers_tar = dist_dir / "clang-resource-headers.tar.gz"
    if not headers_tar.is_file():
        raise FileNotFoundError(f"Missing {headers_tar}")

    with tempfile.TemporaryDirectory(prefix="llvm-apple-wasi-smoke-") as td:
        wd = Path(td).resolve()

        # 1. Verify --version on each LLVM WASI tool
        _run([*_wasmtime_base(wasmtime_bin, wd, dist_dir / "clang-apple.wasm"), "--version"], wd)
        _run(
            [
                *_wasmtime_base(wasmtime_bin, wd, dist_dir / "ld64-lld.wasm", argv0="ld64.lld"),
                "--version",
            ],
            wd,
        )
        _run([*_wasmtime_base(wasmtime_bin, wd, dist_dir / "llvm-ar.wasm"), "--version"], wd)
        _run([*_wasmtime_base(wasmtime_bin, wd, dist_dir / "llvm-lipo.wasm"), "--version"], wd)
        _run([*_wasmtime_base(wasmtime_bin, wd, dist_dir / "llvm-strip.wasm"), "--version"], wd)

        # 2. Extract Clang builtin resource headers
        res_dir = wd / "clang-resource"
        res_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(headers_tar, "r:gz") as tf:
            tf.extractall(res_dir, filter="data")

        # 3. Compile standalone C + Objective-C units targeting arm64-apple-ios16.0 (in-process -cc1)
        (wd / "hello.c").write_text(
            "#include <stdint.h>\n"
            "extern int32_t objc_helper_value(void);\n"
            "extern void _exit(int status);\n"
            "int main(void) {\n"
            "    int32_t v = objc_helper_value();\n"
            "    _exit((int)(v - 42));\n"
            "    return 0;\n"
            "}\n",
            encoding="utf-8",
        )
        (wd / "objc_unit.m").write_text(
            "#include <stdint.h>\n"
            "__attribute__((objc_root_class))\n"
            "@interface SmokeRoot\n"
            "+ (int32_t)answer;\n"
            "@end\n"
            "@implementation SmokeRoot\n"
            "+ (int32_t)answer { return 42; }\n"
            "@end\n"
            "int32_t objc_helper_value(void) { return [SmokeRoot answer]; }\n",
            encoding="utf-8",
        )

        clang_base = _wasmtime_base(wasmtime_bin, wd, dist_dir / "clang-apple.wasm")
        _run(
            [
                *clang_base,
                "-target",
                "arm64-apple-ios16.0",
                "-resource-dir",
                "clang-resource",
                "-O2",
                "-c",
                "hello.c",
                "-o",
                "hello.o",
            ],
            wd,
        )
        _run(
            [
                *clang_base,
                "-target",
                "arm64-apple-ios16.0",
                "-resource-dir",
                "clang-resource",
                "-x",
                "objective-c",
                "-fobjc-runtime=ios-16.0",
                "-O2",
                "-c",
                "objc_unit.m",
                "-o",
                "objc_unit.o",
            ],
            wd,
        )

        for obj_name in ("hello.o", "objc_unit.o"):
            cpu, ftype, _ = _inspect_macho64(wd / obj_name)
            assert cpu == CPU_TYPE_ARM64, f"Expected ARM64 in {obj_name}, got 0x{cpu:x}"
            assert ftype == MH_OBJECT, f"Expected MH_OBJECT in {obj_name}, got 0x{ftype:x}"

        # 4. Archive objc_unit.o via llvm-ar.wasm
        _run(
            [*_wasmtime_base(wasmtime_bin, wd, dist_dir / "llvm-ar.wasm"), "rcs", "libobjc_unit.a", "objc_unit.o"],
            wd,
        )
        assert (wd / "libobjc_unit.a").read_bytes().startswith(b"!<arch>\n")

        # 5. Link ARM64 iOS Mach-O executable via ld64-lld.wasm with synthetic open YAML .tbd stub
        (wd / "libSystem.tbd").write_text(
            "--- !tapi-tbd\n"
            "tbd-version:     4\n"
            "targets:         [ arm64-ios ]\n"
            "install-name:    '/usr/lib/libSystem.B.dylib'\n"
            "exports:\n"
            "  - targets:         [ arm64-ios ]\n"
            "    symbols:         [ __exit, _objc_msgSend, __objc_empty_cache, __objc_empty_vtable ]\n"
            "...\n",
            encoding="utf-8",
        )
        _run(
            [
                *_wasmtime_base(wasmtime_bin, wd, dist_dir / "ld64-lld.wasm", argv0="ld64.lld"),
                "-arch",
                "arm64",
                "-platform_version",
                "ios",
                "16.0",
                "16.0",
                "-e",
                "_main",
                "hello.o",
                "libobjc_unit.a",
                "libSystem.tbd",
                "-o",
                "smoke-arm64",
            ],
            wd,
        )

        cpu, ftype, _ = _inspect_macho64(wd / "smoke-arm64")
        assert cpu == CPU_TYPE_ARM64, f"Expected ARM64 executable, got 0x{cpu:x}"
        assert ftype == MH_EXECUTE, f"Expected MH_EXECUTE, got 0x{ftype:x}"

        # 6. Verify llvm-lipo.wasm + llvm-strip.wasm on the linked ARM64 Mach-O
        _run([*_wasmtime_base(wasmtime_bin, wd, dist_dir / "llvm-lipo.wasm"), "smoke-arm64", "-archs"], wd)
        _run(
            [*_wasmtime_base(wasmtime_bin, wd, dist_dir / "llvm-strip.wasm"), "-x", "smoke-arm64", "-o", "smoke-arm64-stripped"],
            wd,
        )
        cpu_s, ftype_s, _ = _inspect_macho64(wd / "smoke-arm64-stripped")
        assert cpu_s == CPU_TYPE_ARM64 and ftype_s == MH_EXECUTE

        # 7. Optional integration test with apple-cross-core.wasm (codesign + version)
        core_wasm = dist_dir / "apple-cross-core.wasm"
        if core_wasm.is_file():
            _run([*_wasmtime_base(wasmtime_bin, wd, core_wasm), "version"], wd)
            _run(
                [
                    *_wasmtime_base(wasmtime_bin, wd, core_wasm),
                    "codesign",
                    "--identifier",
                    "org.example.smoke",
                    "smoke-arm64-stripped",
                ],
                wd,
            )
            _, _, cmds = _inspect_macho64(wd / "smoke-arm64-stripped")
            assert LC_CODE_SIGNATURE in cmds, "apple-cross-core.wasm codesign did not embed LC_CODE_SIGNATURE"
            _run(
                [
                    *_wasmtime_base(wasmtime_bin, wd, core_wasm),
                    "macho-verify",
                    "--strict-codesign",
                    "--no-check-linkage",
                    "smoke-arm64-stripped",
                ],
                wd,
            )
            print("Verified apple-cross-core.wasm codesign + macho-verify --strict-codesign!", flush=True)
        else:
            print("Note: apple-cross-core.wasm not present in dist; skipped optional core smoke test.", flush=True)

    print("ALL_WASI_SMOKE_TESTS_PASSED", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
