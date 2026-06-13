# GPU 加速配置

## 当前状态

| 组件 | 状态 | 说明 |
|------|------|------|
| PyTorch CUDA | ✅ 可用 | CUDA 13.0，bge-m3 Embedding 已用 GPU |
| ONNX Runtime | ❌ CPU-only | RapidOCR 跑在 CPU 上，PDF 解析慢 |

RapidOCR 使用 ONNX Runtime 做推理，当前安装的 `onnxruntime` 是 CPU 版。

## 修复步骤

### 1. 卸载 CPU 版，安装 GPU 版

```bash
pip uninstall onnxruntime -y
pip install onnxruntime-gpu
```

### 2. 验证 GPU 是否可用

```bash
python -c "
import onnxruntime as ort
providers = ort.get_available_providers()
print('Providers:', providers)
if 'CUDAExecutionProvider' in providers:
    print('✅ ONNX Runtime GPU 可用')
else:
    print('❌ GPU 不可用，请检查 CUDA 兼容性')
"
```

期望输出包含 `CUDAExecutionProvider`。

### 3. 如果 GPU 版装不上

ONNX Runtime GPU 需要与 CUDA 版本严格匹配。你当前的 CUDA 是 13.3（系统）/ 13.0（PyTorch）。

如果 `pip install onnxruntime-gpu` 失败或 GPU 不可用，尝试指定版本：

```bash
# 查看可用版本
pip index versions onnxruntime-gpu

# 尝试最新版
pip install onnxruntime-gpu==1.21.0
```

### 4. 备选方案：使用 RapidOCR 的 OpenVINO 引擎

如果 ONNX GPU 兼容不了，RapidOCR 也支持 OpenVINO 推理引擎（Intel GPU/CPU 优化）：

```bash
pip install rapidocr-openvino
```

然后在 Docling 调用前设置环境变量或在 `config.py` 中切换引擎。

## 性能预期

| 引擎 | PDF 解析速度（每页） |
|------|---------------------|
| ONNX CPU | 3~8 秒 |
| ONNX GPU | 0.3~1 秒 |
| 无 OCR（纯文本 PDF） | <1 秒（无需 OCR） |

> **注意：** 仅扫描件/图片型 PDF 会触发 OCR。你的教案 PPT 多数是文本型 PDF，OCR 只在图文混排页面调用。
