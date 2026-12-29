"""
PyInstaller 打包脚本（可选）
若无 C 编译器，直接用 run.bat 启动即可，无需打包
"""
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent


def build():
    print("=" * 60)
    print("  LoRA 训练工具 - PyInstaller 打包")
    print("=" * 60)

    try:
        import PyInstaller
    except ImportError:
        print("❌ 请先安装 PyInstaller: pip install pyinstaller")
        sys.exit(1)

    mode = os.environ.get("BUILD_MODE", "onedir")

    hidden_imports = [
        "diffusers", "transformers", "accelerate", "safetensors", "peft",
        "gradio", "gradio.components", "gradio.themes",
        "yaml", "PIL", "torch", "numpy", "huggingface_hub",
        "tqdm", "packaging", "requests",
    ]
    hidden_args = []
    for imp in hidden_imports:
        hidden_args.extend(["--hidden-import", imp])

    collect_args = []
    for pkg in ["torch", "diffusers", "transformers", "accelerate", "gradio", "safetensors", "peft", "huggingface_hub"]:
        collect_args.extend(["--collect-all", pkg])

    copy_meta_args = []
    for pkg in ["torch", "diffusers", "transformers", "gradio", "peft", "huggingface_hub"]:
        copy_meta_args.extend(["--copy-metadata", pkg])

    data_args = []
    for f in ["config.yaml"]:
        fp = PROJECT_ROOT / f
        if fp.exists():
            data_args.extend(["--add-data", f"{fp}{os.pathsep}."])

    for d in ["datasets", "models", "outputs"]:
        dp = PROJECT_ROOT / d
        if dp.exists():
            data_args.extend(["--add-data", f"{dp}{os.pathsep}{d}"])

    exclude_args = []
    for mod in ["matplotlib", "pandas", "scipy", "IPython", "jupyter", "notebook", "tkinter"]:
        exclude_args.extend(["--exclude-module", mod])

    cmd_parts = [
        sys.executable, "-m", "PyInstaller",
        f"--{mode}",
        "--name=LoRA训练工具",
        "--console",
    ]

    cmd_parts.extend(hidden_args)
    cmd_parts.extend(collect_args)
    cmd_parts.extend(copy_meta_args)
    cmd_parts.extend(data_args)
    cmd_parts.extend(exclude_args)

    cmd_parts.extend([
        "--clean", "--noconfirm",
        f"--distpath={PROJECT_ROOT / 'dist'}",
        f"--workpath={PROJECT_ROOT / 'build'}",
        f"--specpath={PROJECT_ROOT}",
    ])

    cmd_parts.append(str(PROJECT_ROOT / "main.py"))

    cmd = " ".join(cmd_parts)
    print(f"\n📦 打包命令:\n{cmd}\n")
    print("⏳ 正在打包...\n")

    ret = os.system(cmd)

    if ret == 0:
        dist_dir = PROJECT_ROOT / "dist" / "LoRA训练工具"
        print(f"\n✅ 打包完成！输出: {dist_dir}")
    else:
        print("\n❌ 打包失败，建议直接用 run.bat 运行")
        sys.exit(ret)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["onedir", "onefile"], default="onedir")
    args = parser.parse_args()
    os.environ["BUILD_MODE"] = args.mode
    build()
