# 环境问题诊断与修复指南

> 诊断时间：2026-06-12
> 症状：`python rebuild.py` 执行时间非常长，GPU 未被利用

---

## 硬件环境

| 项目 | 状态 |
|------|------|
| GPU | ✅ NVIDIA GeForce RTX 5060 Ti (8GB VRAM) |
| CUDA Driver | ✅ 13.3 (610.47) |
| GPU 当前占用 | 1000 MiB / 8151 MiB (空闲) |

## 已修复的问题

### ✅ 问题 1：`config.py` 强制使用 CPU（已修复）

**位置**：`config.py:36`

```python
# 修复前
EMBEDDING_DEVICE = "cpu"

# 修复后
EMBEDDING_DEVICE = "cuda"
```

**影响**：BGE-M3 是一个 2.2GB 的 1024 维 embedding 模型。在 CPU 上生成向量比 GPU 慢 **10–50 倍**。如果你的文档被切成几百个 chunk，CPU 需要几分钟甚至十几分钟，GPU 只需要几十秒。

### ✅ 问题 2：`EMBEDDING_BATCH_SIZE` 过小（已修复）

**位置**：`config.py:37`

```python
# 修复前
EMBEDDING_BATCH_SIZE = 32

# 修复后
EMBEDDING_BATCH_SIZE = 128
```

**影响**：GPU 擅长并行计算，batch size 32 喂不饱 RTX 5060 Ti。128 可以显著提升吞吐量，8GB 显存完全够用。

---

## 仍需手动修复的问题

### ❌ 问题 3：Conda 环境缺少所有依赖（需手动安装）

`rag_agent` 环境中目前仅安装了 4 个包：

```
packaging  26.0
pip        26.1.1
setuptools 82.0.1
wheel      0.46.3
```

**`torch`、`sentence-transformers`、`llama-index` 等全部缺失。**

#### 修复步骤（在终端中执行）

```bash
# 1. 激活 conda 环境
conda activate rag_agent

# 2. 安装 PyTorch（CUDA 12.4 版本，兼容你的 CUDA 13.3 驱动）
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124

# 3. 验证 PyTorch 能否识别 GPU
python -c "import torch; print(f'CUDA available: {torch.cuda.is_available()}'); print(f'GPU: {torch.cuda.get_device_name(0)}')"
# 期望输出: CUDA available: True / GPU: NVIDIA GeForce RTX 5060 Ti

# 4. 安装其余依赖
pip install -r requirements.txt
```

### ❌ 问题 4：`config.py` 缺少 GPU 可用性自动检测（建议优化）

当前 `EMBEDDING_DEVICE` 是硬编码的 `"cuda"`。如果换到无 GPU 的机器上会直接报错。建议改为自动检测：

```python
# config.py 中替换为：
import torch
EMBEDDING_DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
EMBEDDING_BATCH_SIZE = 128 if torch.cuda.is_available() else 32
```

> 注意：这会引入 `config.py` 对 `torch` 的依赖，需确保 torch 先安装。

### ⚠️ 问题 5：CUDA 版本兼容性说明

你的驱动版本是 CUDA 13.3，这是 2026 年的最新版本。PyTorch 目前官方预编译包最高支持 CUDA 12.8，但 **NVIDIA 驱动向下兼容**，CUDA 12.x 的 PyTorch 可以在 CUDA 13.3 驱动上正常运行，无需担心。

如果用 `pip install torch` 不指定 `--index-url`，会安装 CPU-only 版本（没有 CUDA 支持），这就是之前的问题根源。

---

## 验证修复效果

安装完依赖后，运行以下命令验证：

```bash
python -c "
from src.chunking_and_embed import create_embedding_model
import time
model = create_embedding_model()
print(f'Device: {model._model.device}')  # 应显示 cuda:0
# 快速 benchmark
t0 = time.time()
_ = model.get_text_embedding('测试文本 ' * 100)
print(f'Single embedding: {time.time() - t0:.2f}s')
"
```

如果 `Device` 显示 `cuda:0` 且单次 embedding < 0.1s，说明 GPU 已正常工作。

---

## 总结

| 问题 | 严重程度 | 状态 |
|------|----------|------|
| `EMBEDDING_DEVICE = "cpu"` | 🔴 致命 | ✅ 已修复 |
| `EMBEDDING_BATCH_SIZE = 32` | 🟡 次要 | ✅ 已修复 |
| 依赖未安装 | 🔴 致命 | ❌ 需手动 `pip install` |
| 缺少 GPU 自动检测 | 🟡 改善 | 建议后续优化 |
