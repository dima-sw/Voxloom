"""Report the machine and verify execution of a CUDA kernel."""
import platform
import sys

import imageio_ffmpeg
import psutil


def main():
    print(platform.platform(), "Python", platform.python_version())
    print(f"RAM {psutil.virtual_memory().total / 2**30:.1f} GiB")
    print("FFmpeg", imageio_ffmpeg.get_ffmpeg_version())
    import torch

    print("PyTorch", torch.__version__, "CUDA runtime", torch.version.cuda)
    if not torch.cuda.is_available():
        print("CUDA is unavailable. Check the NVIDIA driver.")
        return 2
    device = torch.cuda.get_device_properties(0)
    print(device.name, "compute capability", torch.cuda.get_device_capability())
    print("Architectures", ", ".join(torch.cuda.get_arch_list()), "BF16", torch.cuda.is_bf16_supported())
    free, total = torch.cuda.mem_get_info()
    print(f"Free VRAM {free / 2**20:.0f} / {total / 2**20:.0f} MiB")
    x = torch.arange(64, dtype=torch.float32, device="cuda")
    assert x.square().sum().item() == 85344
    print("CUDA kernel test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
