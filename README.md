# Linux IOMMU 子系统 Patch 追踪器

追踪、分类和报告 Linux 内核 IOMMU (Input-Output Memory Management Unit) 子系统的 patch 提交情况。从 patchwork.kernel.org 全局搜索获取数据，自动过滤非 IOMMU 相关 patch、去重多版本、按代码量过滤微小修改、生成中文报告。

## 快速开始

### 1. 获取数据并生成报告

```bash
python3 process_iommu_patches.py --force-refetch
```

> 数据自动保存到 `patchwork_data/all_patches.json`。后续运行使用已有数据，重新获取需加 `--force-refetch`。

### 2. 查看结果

- **报告**: `iommu-patches-tracker-data/REPORT.md`
- **数据**: `iommu-patches-tracker-data/patches_data.json`
- **元数据**: `iommu-patches-tracker-data/metadata.json`

## 配置

### 修改日期范围

编辑 `process_iommu_patches.py` 开头的配置：

```python
DEFAULT_START_DATE = "2026-02-01"   # 起始日期
DEFAULT_END_DATE = "2026-05-06"     # 结束日期
```

### 修改代码量过滤阈值

```python
# 在 filter_by_code_lines() 函数中：
# 移除/删除类 patches：默认 < 200 行则过滤
# 修复/新增类 patches：默认 < 100 行则过滤
```

### 自定义组织映射

在 `ORG_MAP` 字典中添加域名映射：

```python
ORG_MAP = {
    'intel.com': 'Intel',
    'nvidia.com': 'NVIDIA',
    'your-company.com': 'Your Company',
}
```

## 处理流程

```
[0/7] 从 patchwork.kernel.org 全局搜索获取 IOMMU patches（--force-refetch）
[1/7] 加载 patches 数据
[2/7] 过滤非 IOMMU 相关 patch（排除 QEMU、DT、GPU、VFIO 等子系统）
[3/7] 跨 series 去重（相同基础标题只保留最新版本）
[4/7] 获取代码变更量并按阈值过滤
[5/7] 应用 Cover Letter 逻辑
[6/7] 生成中文报告
[7/7] 保存数据
```

## 功能特性

1. **IOMMU 相关性过滤**: 通过 subject prefix 白名单/黑名单识别 drivers/iommu 相关 patch
2. **多版本去重**: 按 base title 跨 series 去重，只保留最新版本
3. **代码量过滤**: 移除类 < 200 行、修复/新增类 < 100 行的小修改自动过滤
4. **Cover Letter 展示**: 多 patch 系列只要有一个达到代码阈值，就用 cover letter 代表
5. **按组织分类**: 按贡献者邮箱域名归类（NVIDIA、Intel、Google、AMD、Qualcomm 等）
6. **按子系统分类**: 按 IOMMU 内部驱动模块细分
7. **中文概括**: 每个 patch 提供至少 50 字的中文描述

## 项目结构

```
iommu-patches-tracker/
├── process_iommu_patches.py          # 主数据处理脚本
├── README.md
├── LICENSE
├── .gitignore
├── patchwork_data/                   # 原始输入数据
│   └── all_patches.json
├── iommu-patches-tracker-data/       # 输出目录
│   ├── REPORT.md                     # 中文报告
│   ├── patches_data.json             # 处理后的完整数据
│   └── metadata.json                 # 元数据
└── scripts/
    └── quick_push.sh
```

## 分类说明

### 状态分类

| 状态 | 说明 |
|------|------|
| 已合入 | 已被内核主线接受 |
| 社区讨论中 | 正在社区审查讨论 |
| 已关闭 | 被拒绝或被取代（不纳入报告） |

### IOMMU 子系统说明

| 子系统 | 说明 |
|--------|------|
| Intel VT-d | Intel 虚拟化技术定向 I/O (DMA remapping, IRQ remapping) |
| AMD IOMMU | AMD I/O 虚拟化技术 (AMD-Vi) |
| ARM SMMUv3 | ARM 系统 MMU 第三代 (PCIe ATS/PRI 支持) |
| ARM SMMU (v1/v2) | ARM 系统 MMU 第一/二代 (包括 Qualcomm 实现) |
| ARM SMMU Acceleration | SMMUv3 硬件加速 (NVIDIA Tegra241 CMDQV) |
| RISC-V IOMMU | RISC-V 架构 IOMMU 驱动 |
| IOMMUFD | 基于文件描述符的 IOMMU 用户空间接口 |
| IOMMU DMA-API | IOMMU 与 DMA 映射 API 的集成层 |
| IOMMU I/O Page Table | IOMMU 页表管理 (io-pgtable 库) |
| IOMMU Pages | 物理内存页分配与 IOMMU 映射管理 |
| IOMMUPT | IOMMU 页表遍历与操作框架 |
| Intel IOMMU Accelerator | Intel IOMMU 硬件加速器支持 |
| IOMMU SVA/SVM | 共享虚拟地址 (PASID, PRI) |

### 数据来源说明

由于 patchwork.kernel.org 没有独立的 IOMMU 项目，IOMMU patches 散布在多个项目
（KVM、ARM kernel、RISC-V、Devicetree 等）中。本工具通过全局搜索 `q=iommu` 获取
候选 patches，再通过 subject prefix 白名单/黑名单进行精确过滤，排除 QEMU 模拟器、
设备树、GPU 驱动等非 drivers/iommu 的 patches。

## 依赖

- Python 3.6+
- `requests` 库

```bash
pip install requests
```

## 许可证

MIT
