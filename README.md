# llvm-apple-wasi

**Zero fork, Zero Apple SDK, Pure WASI — Streamlined LLVM/Clang/LLD Mach-O Toolchain for 📱 iOS/iPadOS a-Shell, HarmonyOS & WASI Hosts.**

**English** · [简体中文](README.zh-CN.md)

[![CI](https://img.shields.io/github/actions/workflow/status/ShintoKosei/llvm-apple-wasi/build-wasi-llvm.yml?branch=main&logo=githubactions&logoColor=white&label=CI)](https://github.com/ShintoKosei/llvm-apple-wasi/actions/workflows/build-wasi-llvm.yml)
[![Companion](https://img.shields.io/badge/Companion-apple--cross--action-2563EB?logo=github&logoColor=white)](https://github.com/ShintoKosei/apple-cross-action)
[![Release](https://img.shields.io/github/v/release/ShintoKosei/llvm-apple-wasi?display_name=tag&logo=github&logoColor=white&label=Release)](https://github.com/ShintoKosei/llvm-apple-wasi/releases)
[![License: Apache-2.0 WITH LLVM-exception](https://img.shields.io/badge/License-Apache--2.0%20WITH%20LLVM--exception-2563EB?logo=apache&logoColor=white)](LICENSE)

Compile and link **C / C++ / Objective-C** into **Apple Mach-O (`arm64` / `x86_64`)** binaries inside any **WASI Preview 1** runtime — built from upstream `llvm-project` (`llvmorg-19.1.7`) with in-process `-cc1` and zero `fork`/`posix_spawn`, serving as the clean-room WASI toolchain companion to [`ShintoKosei/apple-cross-action`](https://github.com/ShintoKosei/apple-cross-action).

> **`wasm32-wasip1`** · **`AArch64;X86`** · **`-DCLANG_SPAWN_CC1=OFF`** · **`wasm-opt -Oz`** — 6 slim `.wasm` binaries + zero-symlink builtin headers (`106.33 MiB` total) + `SHA256SUMS.txt`.

## 1. Core Pipeline & Supported Hosts

```mermaid
flowchart LR
    S["Source C / ObjC<br/>macOS / iOS / watchOS<br/>tvOS / visionOS"] --> C["clang-apple.wasm -c<br/>In-Process -cc1<br/>Zero fork / spawn"]
    C --> L["ld64-lld.wasm<br/>Mach-O ARM64 / x86_64<br/>LLD -flavor darwin"]
    L --> R["apple-cross-core.wasm<br/>SDK Synth / 8B Align<br/>Pure-Rust codesign & Pack"]
```

| Execution Host | WASI Runtime & Mode | Integration Role |
| --- | --- | --- |
| **📱 iOS/iPadOS a-Shell** | `~/Library/bin/` (`WKWebView` Wasm JIT `wasm` -> automatic `wasmkit` fallback) | Non-jailbroken App Store Track A build/link/sign driver via `ashell_wasi_driver.py` (zero `fork`, `@args.rsp`, 2-step compile/link) |
| **🏵️ HarmonyOS 7** | `wasmtime` / `iwasm` automatic WASI fallback | Seamless phone/tablet fallback in `apple-cross-action` whenever native Harmonybrew LLVM 19+ is unavailable |
| **🐧 Linux / 🪟 Windows / POSIX WASI** | Any WASI Preview 1 host (`wasmtime` `v29+` / `iwasm`) | Portable cross-compilation, local debugging, and automated cloud E2E verification via [`smoke_test_wasi.py`](scripts/smoke_test_wasi.py) |

## 2. Release Artifacts

Every GitHub Release bundles only open-source upstream LLVM/Clang/LLD WASI binaries, Clang builtin headers, the pure-Rust `apple-cross-core.wasm` integration slot, and deterministic SHA-256 checksums:

| Artifact | Size | Purpose |
| --- | --- | --- |
| **`clang-apple.wasm`** | `50.61 MiB` | Upstream LLVM 19 Clang (`AArch64;X86`, `-DCLANG_SPAWN_CC1=OFF`, integrated assembler, `wasm-opt -Oz`) |
| **`ld64-lld.wasm`** | `32.33 MiB` | Upstream LLD Mach-O linker (`ld64.lld` / `-flavor darwin`, `wasm-opt -Oz`) |
| **`llvm-ar.wasm`** | `8.16 MiB` | Upstream LLVM static archive utility (`wasm-opt -Oz`) |
| **`llvm-lipo.wasm`** | `8.05 MiB` | Upstream LLVM Universal2/Fat Mach-O multiplexer (`wasm-opt -Oz`) |
| **`llvm-strip.wasm`** | `3.07 MiB` | Upstream LLVM Mach-O symbol stripper (`wasm-opt -Oz`) |
| **`clang-resource-headers.tar.gz`** | `0.95 MiB` | Clang builtin compiler headers (`stddef.h`, `stdint.h`, `arm_neon.h`, etc.; zero symlinks) |
| **`apple-cross-core.wasm`** | `3.15 MiB` | Pure-Rust `apple-cross-core` `v2.1.1` (`wasm32-wasip1` `+simd128`, `29` subcommands) for SDK synthesis, Mach-O align/prelink, `codesign`, 6-chain shader matrix & zip/DMG packing |
| **`SHA256SUMS.txt`** | Manifest | Deterministic SHA-256 checksums for every published Release file |

## 3. Quickstart

Run two-step WASI compilation (`-c`) and Mach-O linking directly with `wasmtime`, or run the full automated C + Objective-C E2E suite:

```bash
# 0. Unpack Clang builtin resource headers
mkdir -p clang-resource && tar -xzf clang-resource-headers.tar.gz -C clang-resource

# 1. Compile C/ObjC to ARM64 iOS Mach-O object (in-process -cc1, zero fork/spawn)
wasmtime --dir=. clang-apple.wasm \
  -target arm64-apple-ios16.0 -resource-dir ./clang-resource \
  -c hello.c -o hello.o

# 2. Link ARM64 Mach-O executable with ld64.lld in WASI
# Note: bare linking applies only to a zero-external-symbol empty main; for printf/system calls pass a minimal libSystem.tbd stub (see scripts/smoke_test_wasi.py) or -L<sdk>/usr/lib -lSystem
wasmtime --dir=. --argv0 ld64.lld ld64-lld.wasm \
  -arch arm64 -platform_version ios 16.0 16.0 -e _main \
  hello.o -o hello

# Optional: verify full dist/ directory or fetch into 📱 iOS/iPadOS a-Shell (run from the apple-cross-action repo root)
python3 scripts/smoke_test_wasi.py dist
# python3 -m src.ashell_wasi_driver fetch --dest-dir ~/Library/bin --require-core-wasm
```

## 4. Build Configuration

Built reproducibly in [`build-wasi-llvm.yml`](.github/workflows/build-wasi-llvm.yml) from upstream `llvm/llvm-project` (`llvmorg-19.1.7` + [`llvm-19-wasi.patch`](patches/llvm-19-wasi.patch)) with official `wasi-sdk` (`v29`) and slim CMake flags:

```cmake
-DCMAKE_SYSTEM_NAME=WASI
-DLLVM_HOST_TRIPLE=wasm32-wasip1
-DLLVM_TARGETS_TO_BUILD="AArch64;X86"
-DLLVM_ENABLE_PROJECTS="clang;lld"
-DCLANG_SPAWN_CC1=OFF
-DLLVM_ENABLE_THREADS=OFF
-DLLVM_ENABLE_LIBXML2=OFF
-DLLVM_ENABLE_ZSTD=OFF
-DLLVM_ENABLE_ZLIB=OFF
-DCMAKE_BUILD_TYPE=MinSizeRel
```

Post-processed with Binaryen `wasm-opt -Oz --strip-debug --enable-bulk-memory --enable-sign-ext --enable-mutable-globals --enable-nontrapping-float-to-int --enable-simd` and gated by cloud `wasmtime` C + Objective-C -> `ld64.lld` ARM64 Mach-O smoke tests.

## 5. Clean-Room Notice, Companion Repositories & License

| Need | Recommended Repository | License |
| --- | --- | --- |
| Streamlined LLVM/Clang/LLD `wasm32-wasip1` toolchains for `📱 iOS/iPadOS a-Shell`, `HarmonyOS 7` & WASI | [**`ShintoKosei/llvm-apple-wasi`**](https://github.com/ShintoKosei/llvm-apple-wasi) (this repo) | `Apache-2.0 WITH LLVM-exception` |
| Zero-Mac 5-OS build, signing, notarization, packaging, 8-gate DMG/anti-stub verify & TestFlight upload | [**`ShintoKosei/apple-cross-action`**](https://github.com/ShintoKosei/apple-cross-action) | `Apache-2.0` |
| Headless real iOS / macOS VM boot, live UI-tree/screenshot/audio E2E, or CocoaPods `xcodebuild` | [**`ShintoKosei/xcode-linux-arm-action`**](https://github.com/ShintoKosei/xcode-linux-arm-action) | `GPL-3.0-only` |

> **Clean-Room & License**: Licensed under [`Apache-2.0 WITH LLVM-exception`](LICENSE) (matching upstream LLVM Project). **Zero Apple SDK files, headers, `.tbd` stubs, or proprietary binaries** are stored in this repository or redistributed in any Release — Releases ship exclusively open-source LLVM/Clang/LLD WASI binaries, Clang builtin compiler headers, the pure-Rust `apple-cross-core.wasm` integration slot, and `SHA256SUMS.txt`.
