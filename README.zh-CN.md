# llvm-apple-wasi

**零 fork、零 Apple SDK、纯 WASI —— 面向 📱 iOS/iPadOS a-Shell、HarmonyOS 与通用 WASI 宿主的精简 LLVM/Clang/LLD Mach-O 工具链。**

[English](README.md) · **简体中文**

[![CI](https://img.shields.io/github/actions/workflow/status/ShintoKosei/llvm-apple-wasi/build-wasi-llvm.yml?branch=main&logo=githubactions&logoColor=white&label=CI)](https://github.com/ShintoKosei/llvm-apple-wasi/actions/workflows/build-wasi-llvm.yml)
[![Companion](https://img.shields.io/badge/Companion-apple--cross--action-2563EB?logo=github&logoColor=white)](https://github.com/ShintoKosei/apple-cross-action)
[![Release](https://img.shields.io/github/v/release/ShintoKosei/llvm-apple-wasi?display_name=tag&logo=github&logoColor=white&label=Release)](https://github.com/ShintoKosei/llvm-apple-wasi/releases)
[![License: Apache-2.0 WITH LLVM-exception](https://img.shields.io/badge/License-Apache--2.0%20WITH%20LLVM--exception-2563EB?logo=apache&logoColor=white)](LICENSE)

在任意 **WASI Preview 1** 运行时内直接将 **C / C++ / Objective-C** 编译并链接为 **Apple Mach-O（`arm64` / `x86_64`）** 二进制 —— 基于上游 `llvm-project`（`llvmorg-19.1.7`）裁剪构建，进程内直跑 `-cc1` 且零 `fork`/`posix_spawn`，作为 [`ShintoKosei/apple-cross-action`](https://github.com/ShintoKosei/apple-cross-action) 的洁净室 WASI 伴侣工具链。

> **`wasm32-wasip1`** · **`AArch64;X86`** · **`-DCLANG_SPAWN_CC1=OFF`** · **`wasm-opt -Oz`** —— 6 个精简 `.wasm` 二进制 + 零软链编译器内置头文件（合计 `106.31 MiB`）与 `SHA256SUMS.txt`。

## 一、核心管线与运行宿主矩阵

```mermaid
flowchart LR
    S["C / ObjC 源码<br/>macOS / iOS / watchOS<br/>tvOS / visionOS"] --> C["clang-apple.wasm -c<br/>进程内直跑 -cc1<br/>零 fork / spawn"]
    C --> L["ld64-lld.wasm<br/>Mach-O ARM64 / x86_64<br/>LLD -flavor darwin"]
    L --> R["apple-cross-core.wasm<br/>SDK 合成 / 8B 对齐<br/>纯 Rust codesign 与打包"]
```

| 运行宿主 | WASI 运行时与执行模式 | 集成定位 |
| --- | --- | --- |
| **📱 iOS/iPadOS a-Shell** | `~/Library/bin/`（`WKWebView` Wasm JIT `wasm` -> `wasmkit` 自动兜底） | 未越狱 App Store 轨道 A 编译/链接/签名驱动，配合 `ashell_wasi_driver.py`（零 `fork`、`@args.rsp`、两步编译链接） |
| **🏵️ HarmonyOS 7** | `wasmtime` / `iwasm` 自动 WASI 回退 | 当 HarmonyOS 手机/平板缺少原生 Harmonybrew LLVM 19+ 时，供 `apple-cross-action` 无缝回退调用 |
| **🐧 Linux / 🪟 Windows / POSIX WASI** | 任意 WASI Preview 1 宿主（`wasmtime` `v29+` / `iwasm`） | 跨平台便携交叉编译、本地调试以及通过 [`smoke_test_wasi.py`](scripts/smoke_test_wasi.py) 执行云端自动化端到端验收 |

## 二、发布产物清单

每次 GitHub Release 仅包含上游开源 LLVM/Clang/LLD WASI 二进制、Clang 编译器内置头文件、纯 Rust `apple-cross-core.wasm` 集成槽位及确定性 SHA-256 校验清单：

| 产物文件 | 瘦身大小 | 用途说明 |
| --- | --- | --- |
| **`clang-apple.wasm`** | `50.61 MiB` | 上游 LLVM 19 Clang（`AArch64;X86`、`-DCLANG_SPAWN_CC1=OFF`、内置汇编器、`wasm-opt -Oz`） |
| **`ld64-lld.wasm`** | `32.33 MiB` | 上游 LLD Mach-O 链接器（`ld64.lld` / `-flavor darwin`、`wasm-opt -Oz`） |
| **`llvm-ar.wasm`** | `8.16 MiB` | 上游 LLVM 静态归档打包工具（`wasm-opt -Oz`） |
| **`llvm-lipo.wasm`** | `8.05 MiB` | 上游 LLVM Universal2/Fat Mach-O 胖二进制合成与切片工具（`wasm-opt -Oz`） |
| **`llvm-strip.wasm`** | `3.07 MiB` | 上游 LLVM Mach-O 符号剥离工具（`wasm-opt -Oz`） |
| **`clang-resource-headers.tar.gz`** | `0.95 MiB` | Clang 编译器内置头文件（`stddef.h`、`stdint.h`、`arm_neon.h` 等，零符号链接） |
| **`apple-cross-core.wasm`** | `3.13 MiB` | 纯 Rust `apple-cross-core` `v2.1.0`（`wasm32-wasip1` `+simd128`，`29` 子命令），提供 SDK 合成、Mach-O 对齐/预链接、`codesign`、6 链着色器矩阵与打包能力 |
| **`SHA256SUMS.txt`** | 校验清单 | 全部 Release 产物的确定性 SHA-256 哈希清单 |

## 三、快速上手

使用 `wasmtime` 直接执行两步 WASI 编译（`-c`）与 Mach-O 链接，或运行完整 C + Objective-C 端到端验收脚本：

```bash
# 0. 解压 Clang 内置编译器头文件
mkdir -p clang-resource && tar -xzf clang-resource-headers.tar.gz -C clang-resource

# 1. 将 C/ObjC 编译为 ARM64 iOS Mach-O 目标文件（进程内 -cc1，零 fork/spawn）
wasmtime --dir=. clang-apple.wasm \
  -target arm64-apple-ios16.0 -resource-dir ./clang-resource \
  -c hello.c -o hello.o

# 2. 在 WASI 中使用 ld64.lld 链接 ARM64 Mach-O 可执行文件
# 注：裸链仅适用于零外部符号的空 main；若引用 printf 等系统符号请参照 scripts/smoke_test_wasi.py 传入最小 libSystem.tbd 桩或 -L<sdk>/usr/lib -lSystem
wasmtime --dir=. --argv0 ld64.lld ld64-lld.wasm \
  -arch arm64 -platform_version ios 16.0 16.0 -e _main \
  hello.o -o hello

# 可选：验收整个 dist/ 产物目录，或在 📱 iOS/iPadOS a-Shell 中一键拉取（需在 apple-cross-action 仓库根目录下执行）
python3 scripts/smoke_test_wasi.py dist
# python3 -m src.ashell_wasi_driver fetch --dest-dir ~/Library/bin --require-core-wasm
```

## 四、CMake 精简裁剪配置

通过 [`build-wasi-llvm.yml`](.github/workflows/build-wasi-llvm.yml) 基于上游 `llvm/llvm-project`（`llvmorg-19.1.7` + [`llvm-19-wasi.patch`](patches/llvm-19-wasi.patch)）与官方 `wasi-sdk`（`v29`）可复现构建，核心裁剪参数如下：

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

构建后统一经 Binaryen `wasm-opt -Oz --strip-debug --enable-bulk-memory --enable-sign-ext --enable-mutable-globals --enable-nontrapping-float-to-int --enable-simd` 瘦身，并由云端 `wasmtime` C + Objective-C -> `ld64.lld` ARM64 Mach-O 端到端冒烟门禁验证。

## 五、洁净室声明、伴侣仓库与开源许可

| 场景需求 | 推荐仓库 | 许可证 |
| --- | --- | --- |
| 面向 `📱 iOS/iPadOS a-Shell`、`HarmonyOS 7` 与 WASI 的精简 LLVM/Clang/LLD `wasm32-wasip1` 工具链 | [**`ShintoKosei/llvm-apple-wasi`**](https://github.com/ShintoKosei/llvm-apple-wasi)（本仓） | `Apache-2.0 WITH LLVM-exception` |
| 零 Mac 五端编译、签名、公证、全格式打包、8 门 DMG/反桩校验与 TestFlight 直传 | [**`ShintoKosei/apple-cross-action`**](https://github.com/ShintoKosei/apple-cross-action) | `Apache-2.0` |
| 无头真 iOS / macOS 虚拟机启动、实时 UI 树/截屏/音频 E2E 或 CocoaPods `xcodebuild` | [**`ShintoKosei/xcode-linux-arm-action`**](https://github.com/ShintoKosei/xcode-linux-arm-action) | `GPL-3.0-only` |

> **洁净室声明与开源许可**：本项目基于 [`Apache-2.0 WITH LLVM-exception`](LICENSE) 协议开源（与上游 LLVM Project 保持一致）。本仓库与全部 Release 均**零 Apple SDK 文件、零苹果头文件、零 `.tbd` 存根、零专有二进制** —— 仅分发上游开源 LLVM/Clang/LLD WASI 二进制、Clang 编译器内置头文件、纯 Rust `apple-cross-core.wasm` 集成槽位及 `SHA256SUMS.txt`。
