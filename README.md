# llvm-apple-wasi

Streamlined **WebAssembly (`wasm32-wasip1`)** build of upstream LLVM Clang, `ld64.lld`, `llvm-ar`, `llvm-lipo`, and `llvm-strip` configured for Apple Mach-O cross-compilation (`AArch64` and `X86`) with in-process `-cc1` execution (`-DCLANG_SPAWN_CC1=OFF`) and zero `fork`/`posix_spawn` calls.

Designed as the clean-room companion WASI toolchain for [`ShintoKosei/apple-cross-action`](https://github.com/ShintoKosei/apple-cross-action) across:

- **iOS / iPadOS `a-Shell`** (`~/Library/bin/` via `WKWebView` Wasm JIT)
- **HarmonyOS phones / tablets** (`wasmtime` / `iwasm` fallback when native LLVM 19+ is unavailable)
- **Any POSIX/Windows WASI Preview 1 host** running `wasmtime` or `iwasm`

## Clean-Room & Licensing Notice

- Licensed under **`Apache-2.0 WITH LLVM-exception`** (matching upstream LLVM Project).
- **Zero Apple SDK files, headers, `.tbd` stubs, or proprietary binaries** are stored in this repository or published in its Releases.
- Releases contain only open-source upstream LLVM/Clang/LLD WASI binaries, Clang builtin compiler headers (`clang-resource-headers.tar.gz`), an optional pure-Rust `apple-cross-core.wasm` integration slot, and `SHA256SUMS.txt`.

## Release Artifacts

| Artifact | Purpose |
|---|---|
| `clang-apple.wasm` | Upstream LLVM Clang (`AArch64;X86`, `-DCLANG_SPAWN_CC1=OFF`, integrated assembler, `wasm-opt -Oz`) |
| `clang-resource-headers.tar.gz` | Clang compiler builtin headers (`stddef.h`, `stdint.h`, `arm_neon.h`, etc., zero symlinks) |
| `ld64-lld.wasm` | Upstream LLD Mach-O linker (`ld64.lld` / `-flavor darwin`, `wasm-opt -Oz`) |
| `llvm-ar.wasm` | Upstream LLVM static archive utility (`wasm-opt -Oz`) |
| `llvm-lipo.wasm` | Upstream LLVM Universal/Fat Mach-O multiplexer (`wasm-opt -Oz`) |
| `llvm-strip.wasm` | Upstream LLVM Mach-O symbol stripper (`wasm-opt -Oz`) |
| `apple-cross-core.wasm` | *(Integration slot)* Pure-Rust `apple-cross-core` compiled for `wasm32-wasip1` (`+simd128`) from `ShintoKosei/apple-cross-action` |
| `SHA256SUMS.txt` | Deterministic SHA-256 checksums for every published artifact |

## Build Configuration

All `.wasm` tools are built from upstream `llvm/llvm-project` using official `wasi-sdk` with:

```cmake
-DCMAKE_SYSTEM_NAME=WASI
-DLLVM_TARGETS_TO_BUILD="AArch64;X86"
-DLLVM_ENABLE_PROJECTS="clang;lld"
-DCLANG_SPAWN_CC1=OFF
-DLLVM_ENABLE_THREADS=OFF
-DLLVM_ENABLE_LIBXML2=OFF
-DLLVM_ENABLE_ZSTD=OFF
-DLLVM_ENABLE_ZLIB=OFF
-DCMAKE_BUILD_TYPE=MinSizeRel
```

Followed by `wasm-opt -Oz --strip-debug` size optimization and automated `wasmtime` end-to-end C + Objective-C compile (`-c`) -> `ld64-lld.wasm` ARM64 Mach-O link verification.

## Quick Verification with `wasmtime`

```bash
# Compile C to ARM64 iOS Mach-O object (in-process -cc1, no fork/spawn)
wasmtime --dir=. clang-apple.wasm \
  -target arm64-apple-ios16.0 -resource-dir ./clang-resource \
  -c hello.c -o hello.o

# Link ARM64 Mach-O executable with ld64.lld in WASI
wasmtime --dir=. --argv0 ld64.lld ld64-lld.wasm \
  -arch arm64 -platform_version ios 16.0 16.0 -e _main \
  hello.o -o hello
```
