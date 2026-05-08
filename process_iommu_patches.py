#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Linux IOMMU Patches Tracker
从 patchwork.kernel.org 全局搜索获取 IOMMU 相关 patch，整理分类并生成中文报告
"""

import json
import os
import re
import requests
from datetime import datetime
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

# ============== 配置 ==============
OUTPUT_DIR = "iommu-patches-tracker-data"
GITHUB_REPO = "https://github.com/IAMHCHCH/iommu-patches-tracker"
AUTHOR = "IAMHCHCH <510725557@qq.com>"

DEFAULT_START_DATE = "2026-02-01"
DEFAULT_END_DATE = "2026-05-06"

SEARCH_QUERY = "iommu"

# ============== 组织映射 ==============
ORG_MAP = {
    'intel.com': 'Intel',
    'linux.intel.com': 'Intel',
    'amd.com': 'AMD',
    'amd.com.cn': 'AMD',
    'qualcomm.com': 'Qualcomm',
    'huawei.com': 'Huawei',
    'hisilicon.com': 'HiSilicon',
    'google.com': 'Google',
    'kernel.org': 'Kernel.org',
    'linaro.org': 'Linaro',
    'redhat.com': 'Red Hat',
    'linux.dev': 'Linux Community',
    'baylibre.com': 'Baylibre',
    'amazon.com': 'Amazon',
    'microsoft.com': 'Microsoft',
    'nvidia.com': 'NVIDIA',
    'fb.com': 'Meta',
    'meta.com': 'Meta',
    'ibm.com': 'IBM',
    'linux.ibm.com': 'IBM',
    'de.ibm.com': 'IBM',
    'marvell.com': 'Marvell',
    'nxp.com': 'NXP',
    'mediatek.com': 'MediaTek',
    'samsung.com': 'Samsung',
    'arm.com': 'ARM',
    'canonical.com': 'Canonical',
    'suse.com': 'SUSE',
    'suse.de': 'SUSE',
    'oracle.com': 'Oracle',
    'xilinx.com': 'Xilinx (AMD)',
    'amd.xilinx.com': 'Xilinx (AMD)',
    'spacemit.com': 'SpacemiT',
    'sifive.com': 'SiFive',
    'starfivetech.com': 'StarFive',
    'ventanamicro.com': 'Ventana Micro',
    'rivosinc.com': 'Rivos',
    'linux foundation.org': 'Linux Foundation',
    'debian.org': 'Debian',
    'opensource.cirrus.com': 'Cirrus Logic',
    'siemens.com': 'Siemens',
    'gmail.com': 'Individual Contributor',
    '139.com': 'Individual Contributor',
    'qq.com': 'Individual Contributor',
    'protonmail.com': 'Individual Contributor',
    'proton.me': 'Individual Contributor',
    'outlook.com': 'Individual Contributor',
}

# ============== IOMMU 子系统映射 ==============
SUBSYSTEM_PATTERNS = [
    ('Intel VT-d', ['intel_iommu', 'iommu/vt-d', 'intel-iommu', 'vt-d',
                    'intel vt-d', 'dmar']),
    ('AMD IOMMU', ['amd_iommu', 'iommu/amd', 'amd-iommu', 'amd iommu',
                   'amd-vi', 'amd_vi']),
    ('ARM SMMUv3', ['arm-smmu-v3', 'arm_smmu_v3', 'iommu/arm-smmu-v3',
                    'smmuv3', 'smmu-v3', 'smmu v3']),
    ('ARM SMMU (v1/v2)', ['arm-smmu', 'arm_smmu', 'iommu/arm-smmu',
                          'qcom_iommu', 'qcom-iommu']),
    ('ARM SMMU Acceleration', ['smmuv3-accel', 'smmu-accel', 'tegra241-cmdqv',
                               'nvidia-cmdqv', 'cmdqv']),
    ('RISC-V IOMMU', ['riscv/iommu', 'iommu/riscv', 'riscv-iommu',
                      'riscv_iommu', 'riscv iommu']),
    ('IOMMUFD', ['iommufd', 'iommu fd', 'iommufd-lu']),
    ('IOMMU DMA-API', ['iommu/dma', 'iommu-dma', 'dma-iommu']),
    ('IOMMU I/O Page Table', ['io-pgtable', 'iommu/io-pgtable', 'iopgtable']),
    ('IOMMU Pages', ['iommu/pages', 'iommu pages', 'iommupages']),
    ('IOMMUPT', ['iommupt']),
    ('Intel IOMMU Accelerator', ['intel_iommu_accel', 'iommu_accel',
                                 'intel iommu accel']),
    ('IOMMU SVA/SVM', ['sva', 'svm', 'pasid', 'pri', 'iommu.*pasid',
                       'shared virtual']),
    ('IOMMU Core', ['iommu']),
]

# ============== IOMMU 相关性过滤 ==============
IOMMU_SUBJECT_PREFIXES = [
    'iommu', 'iommu/amd', 'iommu/arm-smmu', 'iommu/arm-smmu-v3',
    'iommu/dma', 'iommu/intel', 'iommu/io-pgtable', 'iommu/pages',
    'iommu/riscv', 'iommu/s390', 'iommu/tegra241-cmdqv', 'iommu/vt-d',
    'iommufd', 'iommufd-lu', 'iommufd/selftest', 'iommupt',
    'intel_iommu', 'intel_iommu_accel',
    'amd_iommu',
    'arm-smmu', 'arm-smmu-v3',
    'iommu/fsl', 'iommu/omap', 'iommu/tegra', 'iommu/msm',
    'iommu/mtk', 'iommu/qcom', 'iommu/sprd', 'iommu/sun50i',
    'iommu/rockchip', 'iommu/exynos',
    'acpi/viot',
    'dt-bindings: iommu',
    'smmu', 'smmuv3',
]

NON_IOMMU_SUBJECT_PREFIXES = [
    'accel/tcg',
    'backends/iommufd',
    'drm', 'drm/msm', 'drm/',
    'gpu',
    'hw/', 'hw/arm', 'hw/core', 'hw/i386', 'hw/riscv',
    'tests/qtest', 'tests/qtest/libqos',
    'vfio', 'vfio/pci', 'vfio/iommufd',
    'drivers/perf',
    'spacemit/t100',
    'acpi', 'acpi/',
    'pci/', 'pci:',
    'net/', 'net:',
    'kvm', 'kvm/',
    'xen/', 'xen:',
    'dmaengine', 'dmaengine/',
    'media', 'media/',
    'of', 'of/',
    'arm64',
    'riscv/imsic',
    'sound/', 'sound:',
    'usb/', 'usb:',
    'tty/', 'tty:',
    'block/', 'block:',
    'fs/', 'fs:',
    'nfs', 'nfsd',
    'bpf/', 'bpf:',
    'selftests/', 'selftests:',
    'mm/', 'mm:',
    'sched', 'sched/',
    'cpufreq', 'cpuidle',
    'scripts/', 'scripts:',
    'perf/', 'perf:',
]


def extract_organization(email):
    if not email:
        return 'Individual Contributor'
    email_lower = email.lower()
    for domain, org in ORG_MAP.items():
        if domain in email_lower:
            return org
    return 'Individual Contributor'


def classify_subsystem(title, url=''):
    text = (title + ' ' + url).lower()
    for subsystem, patterns in SUBSYSTEM_PATTERNS:
        for pattern in patterns:
            if pattern in text:
                return subsystem
    return 'General IOMMU'


def extract_version(title):
    patterns = [
        r'\[PATCH\s+v(\d+)\s*,\s*\d+/\d+\]',
        r'\[RFC\s+v(\d+)\s*,\s*\d+/\d+\]',
        r'\[RESEND\s+v(\d+)\s*,\s*\d+/\d+\]',
        r'\[PATCH\s+v(\d+)\]',
        r'\[PATCHv(\d+)\]',
        r'\[RFC\s+v(\d+)\]',
        r'\[RFCv(\d+)\]',
        r'\[RESEND\s+v(\d+)\]',
        r'\[RESENDv(\d+)\]',
        r'\[PATCH\s+.*?\s+v(\d+)\]',
        r'\[v(\d+)\s*,\s*\d+/\d+\]',
        r'\[v(\d+)\]',
    ]
    for pattern in patterns:
        match = re.search(pattern, title, re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def extract_base_title(title):
    base = re.sub(
        r'^\s*\[(?:GIT\s*,\s*PULL|(?:PATCH|RFC|RESEND)[\s,]?v?\d*(?:\s*,\s*\d+/\d+)?|v\d+(?:\s*,\s*\d+/\d+)?)\]\s*',
        '', title, flags=re.IGNORECASE)
    base = re.sub(r'^\s*\[(?:PATCH|RFC|RESEND),\s*v?\d*\s*,\s*\d+/\d+\]\s*',
                  '', base, flags=re.IGNORECASE)
    base = re.sub(r'^\s*\[\d+/\d+\]\s*', '', base)
    return base.strip()


def extract_subject_prefix(title):
    """Extract kernel subsystem prefix from a patch title"""
    clean = re.sub(
        r'^\s*\[(?:GIT\s*,\s*PULL|(?:PATCH|RFC|RESEND)[\s,]?v?\d*(?:\s*,\s*\d+/\d+)?|v\d+(?:\s*,\s*\d+/\d+)?)\]\s*',
        '', title, flags=re.IGNORECASE)
    clean = re.sub(r'^\s*\[(?:PATCH|RFC|RESEND),\s*v?\d*\s*,\s*\d+/\d+\]\s*',
                   '', clean, flags=re.IGNORECASE)
    clean = re.sub(r'^\s*\[\d+\.\d+(?:\.\w+)?\s*,\s*\d+/\d+\]\s*', '',
                   clean, flags=re.IGNORECASE)
    clean = re.sub(r'^\s*\[\d+/\d+\]\s*', '', clean)
    clean = re.sub(r'^\s*\[(?:net(?:-next)?|sched_ext[^\]]*)\]\s*', '',
                   clean, flags=re.IGNORECASE)
    match = re.match(r'^([a-zA-Z0-9_\-/\.]+):\s*', clean)
    if match:
        return match.group(1).lower()
    return None


def is_iommu_related(title, url=''):
    """判断 patch 是否与 IOMMU 子系统相关"""
    title_lower = title.lower()

    if 'git' in title_lower and 'pull' in title_lower and 'iommu' in title_lower:
        return True

    prefix = extract_subject_prefix(title)
    if prefix:
        for blocked in NON_IOMMU_SUBJECT_PREFIXES:
            if prefix == blocked or prefix.startswith(blocked.rstrip('/') + '/'):
                return False
        for allowed in IOMMU_SUBJECT_PREFIXES:
            if prefix == allowed or prefix.startswith(allowed + '/'):
                return True

    # Fallback: strong IOMMU keywords in title
    iommu_keywords = [
        'iommu/', 'iommu:', 'iommu ', 'iommufd', 'intel_iommu',
        'amd_iommu', 'arm-smmu', 'arm_smmu',
        'io-pgtable', 'io_pgtable', 'iommupt',
    ]
    for kw in iommu_keywords:
        if kw in title_lower or kw in url.lower():
            return True

    return False


def is_patch_series(title):
    return bool(re.search(r'\s+\d+/\d+\s', title))


def chinese_summary(title):
    """生成详细的中文概括（至少 50 字）"""
    # 剥离所有标签
    title_clean = re.sub(
        r'^\s*\[(?:GIT\s*,\s*PULL|(?:PATCH|RFC|RESEND)[\s,]?v?\d*(?:\s*,\s*\d+/\d+)?|v\d+(?:\s*,\s*\d+/\d+)?)\]\s*',
        '', title, flags=re.IGNORECASE)
    title_clean = re.sub(r'^\s*\[(?:PATCH|RFC|RESEND),\s*v?\d*\s*,\s*\d+/\d+\]\s*',
                         '', title_clean, flags=re.IGNORECASE)
    title_clean = re.sub(r'^\s*\[\d+\.\d+(?:\.\w+)?\s*,\s*\d+/\d+\]\s*', '',
                         title_clean, flags=re.IGNORECASE)
    title_clean = re.sub(r'^\s*\[\d+/\d+\]\s*', '', title_clean)
    title_clean = re.sub(r'^\s*\[(?:net(?:-next)?|sched_ext[^\]]*)\]\s*', '',
                         title_clean, flags=re.IGNORECASE)
    title_lower = title_clean.lower()

    # 提取组件
    component = ''
    for pattern, label in [
        (r'iommu/vt-d|intel_iommu|intel-iommu', 'VT-d'),
        (r'iommu/amd|amd_iommu|amd-iommu', 'AMD IOMMU'),
        (r'iommu/arm-smmu-v3|arm-smmu-v3|arm_smmu_v3|smmuv3|smmu.?v3',
         'ARM SMMUv3'),
        (r'iommu/arm-smmu|arm-smmu|arm_smmu(?!.*v3)|qcom_iommu|qcom-iommu',
         'ARM SMMU'),
        (r'iommu/riscv|riscv/iommu|riscv-iommu|riscv_iommu', 'RISC-V IOMMU'),
        (r'iommufd|iommu.?fd', 'IOMMUFD'),
        (r'iommu/dma|iommu-dma|dma-iommu', 'DMA-API'),
        (r'iommu/io-pgtable|io-pgtable|io_pgtable', 'I/O Page Table'),
        (r'iommu/pages', 'Pages'),
        (r'iommupt', 'IOMMUPT'),
    ]:
        if re.search(pattern, title_lower):
            component = label
            break

    action = ''
    detail = ''

    # 漏洞修复类
    if re.search(r'use-after-free|uaf', title_lower):
        action, detail = '修复', 'use-after-free 漏洞，防止在 IOMMU 域或设备释放路径中访问已释放的内存对象'
    elif re.search(r'out-of-bounds|oob\b', title_lower):
        action, detail = '修复', '越界访问漏洞，确保 IOMMU 页表遍历和 IOVA 空间操作严格限定在分配范围内'
    elif re.search(r'null\s*ptr|null\s*pointer|NULL\s*ptr', title_lower):
        action, detail = '修复', '空指针解引用问题，在 IOMMU 回调函数和设备操作路径中增加有效性检查'
    elif re.search(r'memory\s*leak|mem\s*leak|memleak', title_lower):
        action, detail = '修复', '内存泄漏问题，在 IOMMU 域释放和页表销毁流程中正确释放分配的内核内存'
    elif re.search(r'buffer\s*overflow|overflow', title_lower) and 'stack' not in title_lower:
        action, detail = '修复', '缓冲区溢出问题，确保 IOMMU 命令队列和数据缓冲区的操作不超出容量限制'
    elif re.search(r'race\s*condition|race\s|concurrent', title_lower):
        action, detail = '修复', '竞态条件问题，通过增加锁保护或调整 IOMMU 操作顺序消除并发访问冲突'
    elif re.search(r'deadlock', title_lower):
        action, detail = '修复', '死锁问题，重新设计 IOMMU 锁的获取顺序或使用 trylock 机制防止无限等待'
    elif re.search(r'double\s*free', title_lower):
        action, detail = '修复', 'double-free 漏洞，确保每个 IOMMU 内存对象只被释放一次'
    elif re.search(r'info\s*leak|information\s*leak', title_lower):
        action, detail = '修复', '信息泄漏问题，防止 IOMMU 相关的内核数据结构未初始化即暴露给用户空间'
    elif re.search(r'dangling\s*pointer|dangling\s*ref', title_lower):
        action, detail = '修复', '悬空指针问题，在 IOMMU 设备或域生命周期结束后清除相关引用'
    elif re.search(r'refcount\s*leak|reference\s*leak|ref\s*leak', title_lower):
        action, detail = '修复', '引用计数泄漏问题，确保 IOMMU 域和设备引用计数正确平衡'
    elif re.search(r'uninit|uninitialized', title_lower):
        action, detail = '修复', '未初始化变量问题，确保 IOMMU 数据结构在首次使用前已正确初始化'
    elif any(k in title_lower for k in
             ['fix', 'bug', 'broken', 'incorrect', 'wrong', 'fail', 'error']):
        action = '修复'
        detail_match = re.search(
            r'(?:fix|bug|broken|incorrect|wrong)\s*:?\s*(.+?)(?:$|in\s|on\s|for\s|when\s|during)',
            title_lower)
        if detail_match:
            detail = detail_match.group(1).strip().rstrip('.,;')
            detail = re.sub(r'^(a|an|the)\s+', '', detail)
        if not detail or len(detail) < 10:
            detail = 'IOMMU 子系统中的功能缺陷或逻辑错误，确保 IOMMU 操作行为符合预期'

    # 安全加固
    elif re.search(r'validate|sanitize|check\s+.*\s+bound|verify\s+.*\s+input',
                   title_lower):
        action, detail = '安全加固', '增加 IOMMU 输入验证和边界检查，防止恶意设备或异常请求导致系统异常'

    # 新增功能
    if not action:
        if re.search(r'add\s+support\s+for', title_lower):
            action = '新增'
            target = re.sub(r'.*add\s+support\s+for\s+', '', title_lower).strip()
            detail = f'支持 {target}，扩展 IOMMU 框架的硬件兼容性和功能覆盖范围'
        elif re.search(r'add\b', title_lower):
            action = '新增'
            detail_match = re.search(
                r'add\s*:?\s*(.+?)(?:$|in\s|on\s|for\s|when\s|to\s)', title_lower)
            if detail_match:
                detail = detail_match.group(1).strip().rstrip(
                    '.,;') + '，扩展 IOMMU 子系统的功能特性'
            else:
                detail = '新的功能特性，增强 IOMMU 子系统的能力'
        elif re.search(r'implement', title_lower):
            action = '实现'
            detail_match = re.search(
                r'implement\s*:?\s*(.+?)(?:$|in\s|on\s|for\s|when\s|to\s)',
                title_lower)
            if detail_match:
                detail = detail_match.group(1).strip().rstrip(
                    '.,;') + '，完善 IOMMU 子系统中缺失的功能接口'
            else:
                detail = '实现 IOMMU 子系统中缺失的功能接口或操作处理逻辑'
        elif re.search(r'introduce', title_lower):
            action = '引入'
            detail_match = re.search(
                r'introduce\s*:?\s*(.+?)(?:$|in\s+\w+\s|on\s+\w+\s|when\s+\w+)',
                title_lower)
            if detail_match:
                captured = detail_match.group(1).strip().rstrip('.,;')
                detail = f'{captured}，扩展 IOMMU 框架的功能范围'
            else:
                detail = '新的功能模块或接口抽象，优化 IOMMU 框架的代码组织'

    # 移除/删除
    if not action:
        if any(k in title_lower for k in
               ['remove', 'drop', 'delete', 'deprecate', 'eliminate']):
            action = '移除'
            detail_match = re.search(
                r'(?:remove|drop|delete|deprecate|eliminate)\s*:?\s*(.+?)(?:$|in\s|on\s|for\s|from)',
                title_lower)
            if detail_match:
                detail = detail_match.group(1).strip().rstrip(
                    '.,;') + '，清理冗余或过时的代码以简化 IOMMU 驱动维护'
            else:
                detail = '清理 IOMMU 子系统中不再需要的代码或功能，降低维护负担'

    # 优化/重构
    if not action:
        if re.search(r'refactor', title_lower):
            action, detail = '重构', '重新组织 IOMMU 代码结构以提升可读性和可维护性'
        elif re.search(r'clean\s*up|cleanup', title_lower):
            action, detail = '清理', 'IOMMU 代码中的风格问题和废弃的命名方式'
        elif re.search(r'simplify', title_lower):
            action, detail = '简化', 'IOMMU 子系统的代码逻辑，减少不必要的复杂度'
        elif re.search(r'optimize|optimise', title_lower):
            action, detail = '优化', 'IOMMU 关键路径的性能表现，降低地址转换和数据访问延迟'
        elif re.search(r'improve', title_lower):
            action = '改进'
            detail_match = re.search(
                r'improve\s*:?\s*(.+?)(?:$|in\s|on\s|for\s|when\s)', title_lower)
            if detail_match:
                detail = detail_match.group(1).strip().rstrip(
                    '.,;') + '，提升 IOMMU 子系统的健壮性和性能'
            else:
                detail = '改进 IOMMU 子系统的代码质量和运行时行为'
        elif re.search(r'rework|re-organize|reorganize', title_lower):
            action, detail = '重写', '重新设计 IOMMU 子系统的部分实现，优化数据流和处理逻辑'

    # 更新/修改
    if not action:
        if re.search(r'update', title_lower):
            action, detail = '更新', 'IOMMU 相关的配置或实现以反映最新的内核标准'
        elif re.search(r'convert|switch\s+to|migrate', title_lower):
            action = '迁移'
            detail_match = re.search(
                r'(?:convert|switch\s+to|migrate)\s*:?\s*(.+?)(?:$|in\s|on\s|for\s)',
                title_lower)
            if detail_match:
                detail = detail_match.group(1).strip().rstrip(
                    '.,;') + '，跟随内核 API 演进方向适配新的接口规范'
            else:
                detail = '将 IOMMU 代码迁移到新内核 API 或框架，保持与主线兼容'
        elif re.search(r'replace\s+.+?\s+with\b', title_lower):
            action = '替换'
            rm = re.search(
                r'replace\s+(.+?)\s+with\s+(.+?)(?:$|in\s|on\s|for\s|to\s|and\s)',
                title_lower)
            if rm:
                detail = f'将 {rm.group(1)} 替换为 {rm.group(2).strip().rstrip(".,;")}，采用更规范或更高效的实现'
            else:
                detail = '用更优的实现方式替换旧代码'
        elif re.search(r'replace\b', title_lower):
            action, detail = '更新', '替换或更新 IOMMU 相关配置项或引用'
        elif re.search(r'rename', title_lower):
            action, detail = '重命名', 'IOMMU 中的符号或函数以更清晰地表达其用途'
        elif re.search(r'move\b.*\bto\b|relocate', title_lower):
            action, detail = '移动', '将代码在 IOMMU 子系统内部重新组织到更合适的位置'
        elif re.search(r'enable\b|activate', title_lower):
            action, detail = '启用', 'IOMMU 子系统中之前被禁用或条件编译的功能'
        elif re.search(r'disable\b|deactivate', title_lower):
            action, detail = '禁用', 'IOMMU 中存在稳定性或安全性问题的功能'
        elif re.search(r'pass\b.*\bto\b|forward\b', title_lower):
            action, detail = '传递', '在 IOMMU 各层之间正确传递参数和状态信息'
        elif re.search(r'\bset\s+\S+\s+to\b', title_lower):
            action = '修改'
            detail_match = re.search(r'set\s+(\S+)\s+to\s+(\S+)', title_lower)
            if detail_match:
                detail = f'将 {detail_match.group(1)} 配置为 {detail_match.group(2)}，调整 IOMMU 运行参数'
            else:
                detail = '调整 IOMMU 配置参数或常量值'

    # 文档
    if not action:
        if re.search(r'document|doc\b|Documentation', title_lower):
            action, detail = '编写', 'IOMMU 子系统的使用文档和 API 说明'
        elif re.search(r'correct\s+typo|typo|spelling', title_lower):
            action, detail = '修正', 'IOMMU 代码和文档中的拼写错误'

    # 测试
    if not action:
        if re.search(r'test|selftest', title_lower):
            action, detail = '添加', 'IOMMU 子系统的测试用例，验证地址转换和设备隔离等关键功能'

    # 回退
    if not action:
        if re.search(r'revert', title_lower):
            action, detail = '回退', '之前的 IOMMU 修改，因为引入了回归问题或发现根本性设计缺陷'

    # 其他
    if not action:
        if re.search(r'backport', title_lower):
            action, detail = '回合', '将主线 IOMMU 修复或功能回合到稳定版本内核'
        elif re.search(r'extend|enhance', title_lower):
            action, detail = '扩展', 'IOMMU 子系统的现有功能，增加新的操作参数或接口能力'
        elif re.search(r'prepare\b|prep\b', title_lower):
            action, detail = '准备', 'IOMMU 子系统为后续重大修改做前置准备'
        elif re.search(r'align|sync|synchronize', title_lower):
            action, detail = '对齐', '使 IOMMU 实现与内核其他子系统的规范保持一致'
        elif re.search(r'\bdon\'t\b|\bdo not\b|\bshould not\b', title_lower):
            action = '限制'
            detail_match = re.search(
                r'(?:don\'t|do not|should not)\s*(.+?)(?:$|in\s|on\s|for\s|when\s)',
                title_lower)
            if detail_match:
                detail = detail_match.group(1).strip().rstrip(
                    '.,;') + '，增加合理的条件判断和安全保护逻辑'
            else:
                detail = '增加访问限制或前置条件检查'

    if not action:
        action = '修改'
        detail = '对 IOMMU 子系统代码进行调整和优化，修正细节问题或适应内核框架的变更'

    # 组装
    parts = []
    if component:
        parts.append(f'[{component}]')
    prefix = ' '.join(parts) + ' ' if parts else ''

    if detail:
        summary = f'{prefix}{action}{detail}'
    else:
        core_desc = title_clean
        core_desc = re.sub(r'^iommu[/\w]*\s*[-:]\s*', '', core_desc)
        core_desc = re.sub(r'^iommu:\s*', '', core_desc)
        core_desc = core_desc.strip()
        summary = f'{prefix}{action} {core_desc[:80]}'

    # 确保至少 50 字
    if len(summary) < 50:
        if '修复' in action:
            summary += '，提升 IOMMU 子系统的稳定性和可靠性，防止潜在的内核异常或崩溃风险'
        elif '新增' in action or '添加' in action:
            summary += '，增强 IOMMU 框架的功能完整性和适用范围，满足更多硬件平台和使用场景的需求'
        elif '移除' in action or '清理' in action:
            summary += '，精简 IOMMU 代码库规模，降低后续维护的复杂度和引入回归问题的风险'
        elif '重构' in action or '优化' in action or '改进' in action:
            summary += '，提升代码的可读性和可维护性，为后续功能迭代奠定更清晰的基础'
        elif '更新' in action or '迁移' in action:
            summary += '，保持 IOMMU 子系统与内核主线的兼容性，适应 API 和框架的演进方向'
        elif '实现' in action:
            summary += '，完善 IOMMU 子系统的功能完备性，确保与硬件平台和上层框架的正确协同'
        elif '引入' in action:
            summary += '，提升 IOMMU 框架的抽象能力和代码可扩展性'
        else:
            summary += '，持续改进 IOMMU 子系统的代码质量和功能完备性'

    return summary


def process_patches(patches_data):
    processed = []
    filtered_count = 0

    for patch in patches_data:
        title = patch.get('name', patch.get('title', ''))
        url = patch.get('web_url', patch.get('url', ''))

        if not is_iommu_related(title, url):
            filtered_count += 1
            continue

        date = patch.get('date', '')[:10] if patch.get('date') else ''
        state = patch.get('state', 'unknown')
        submitter = patch.get('submitter', {})
        email = submitter.get('email', '') if isinstance(submitter, dict) else ''

        organization = extract_organization(email)
        subsystem = classify_subsystem(title, url)
        is_series = is_patch_series(title)
        version = extract_version(title)
        summary = chinese_summary(title)

        if state in ['accepted', 'merged']:
            status = '已合入'
        elif state in ['declined', 'superseded', 'invalid']:
            status = '已关闭'
        else:
            status = '社区讨论中'

        series_info = patch.get('series', [{}])[0] if patch.get('series') else {}
        series_id = series_info.get('id') or patch.get('series_id')
        series_name = series_info.get('name') or patch.get('series_name')

        processed.append({
            'id': patch.get('id'),
            'title': title,
            'url': url,
            'lore_url': patch.get('list_archive_url', ''),
            'date': date,
            'organization': organization,
            'subsystem': subsystem,
            'status': status,
            'state': state,
            'submitter': submitter.get('name', '') if isinstance(submitter,
                                                                 dict) else str(
                submitter),
            'email': email,
            'is_series': is_series,
            'version': version,
            'summary': summary,
            'series_id': series_id,
            'series_name': series_name or title,
        })

    return processed, filtered_count


def deduplicate_by_series(processed_patches):
    by_base_title = {}
    for patch in processed_patches:
        base = extract_base_title(patch['title'])
        if base not in by_base_title:
            by_base_title[base] = []
        by_base_title[base].append(patch)

    final_patches = []
    for base, patches in by_base_title.items():
        if len(patches) == 1:
            final_patches.append(patches[0])
        else:
            versions = [p.get('version') for p in patches if p.get('version')]
            if versions:
                latest = max(patches, key=lambda p: p.get('version') or 0)
            else:
                latest = max(patches, key=lambda p: p['date'])
            final_patches.append(latest)

    return final_patches


def fetch_single_patch_diff(patch_id):
    try:
        resp = requests.get(
            f'https://patchwork.kernel.org/api/patches/{patch_id}/', timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            diff = data.get('diff', '')
            if diff:
                added = len([l for l in diff.split('\n')
                             if l.startswith('+') and not l.startswith('+++')])
                removed = len([l for l in diff.split('\n')
                               if l.startswith('-') and not l.startswith('---')])
                return patch_id, added + removed
        return patch_id, 0
    except Exception:
        return patch_id, 0


def fetch_patch_line_counts(patch_ids, max_workers=8):
    results = {}
    total = len(patch_ids)
    completed = 0
    print(f"  正在获取 {total} 个 patch 的代码量...")
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(fetch_single_patch_diff, pid): pid
                   for pid in patch_ids}
        for future in as_completed(futures):
            pid, count = future.result()
            results[pid] = count
            completed += 1
            if completed % 50 == 0 or completed == total:
                print(f"    进度: {completed}/{total}")
    return results


def filter_by_code_lines(patches, line_counts):
    filtered = []
    removed = []
    for p in patches:
        pid = p.get('id')
        summary = p.get('summary', '')
        lines = line_counts.get(pid, -1)

        if lines < 0:
            filtered.append(p)
            continue

        if any(k in summary for k in
               ['移除', '删除', 'remove', 'drop', 'deprecate', '回退']):
            if lines < 200:
                removed.append((p, lines))
                continue
        elif any(k in summary for k in
                 ['修复', '新增', '添加', '实现', '引入', '重写', '安全加固']):
            if lines < 100:
                removed.append((p, lines))
                continue

        filtered.append(p)

    return filtered, removed


def apply_cover_letters(surviving, code_filtered, pre_filter_patches):
    all_patches_by_series = defaultdict(list)
    for p in pre_filter_patches:
        sid = p.get('series_id')
        if sid:
            all_patches_by_series[sid].append(p)

    filtered_by_series = defaultdict(list)
    for p, lines in code_filtered:
        sid = p.get('series_id')
        if sid:
            filtered_by_series[sid].append((p, lines))

    final_patches = []
    covered_series_ids = set()
    series_covered_count = 0

    for p in surviving:
        sid = p.get('series_id')
        if not sid:
            final_patches.append(p)
            continue

        all_in_series = all_patches_by_series.get(sid, [p])
        if len(all_in_series) <= 1:
            final_patches.append(p)
            continue

        if sid in covered_series_ids:
            continue

        survived_in_series = [sp for sp in surviving if sp.get('series_id') == sid]
        filtered_in_series = filtered_by_series.get(sid, [])
        num_survived = len(survived_in_series)
        num_total = num_survived + len(filtered_in_series)

        series_name = all_in_series[0].get('series_name', '')
        if not series_name:
            first_title = all_in_series[0].get('title', '')
            prefix_match = re.match(r'^([^:]+):', first_title)
            series_name = (prefix_match.group(1) + ': series') if prefix_match else first_title
        series_name = extract_base_title(series_name)

        statuses = [sp.get('status', '社区讨论中') for sp in all_in_series]
        most_common_status = max(set(statuses), key=statuses.count)
        subsystems = [sp.get('subsystem', 'General IOMMU') for sp in all_in_series]
        most_common_subsystem = max(set(subsystems), key=subsystems.count)
        orgs = [sp.get('organization', 'Individual Contributor') for sp in
                all_in_series]
        most_common_org = max(set(orgs), key=orgs.count)
        dates = [sp.get('date', '') for sp in all_in_series if sp.get('date')]
        min_date = min(dates) if dates else ''
        max_date = max(dates) if dates else ''

        qualified_titles = [sp.get('title', '') for sp in survived_in_series]
        qualified_titles_display = qualified_titles[:5]

        cover_letter = {
            'id': None, 'title': series_name,
            'url': all_in_series[0].get('url', ''), 'lore_url': '',
            'date': min_date, 'date_end': max_date,
            'organization': most_common_org, 'subsystem': most_common_subsystem,
            'status': most_common_status, 'state': 'series',
            'submitter': all_in_series[0].get('submitter', ''), 'email': '',
            'is_cover_letter': True, 'series_id': sid,
            'version': all_in_series[0].get('version'),
            'summary': chinese_summary(series_name),
            'patch_count': num_total, 'qualified_count': num_survived,
            'qualified_titles': qualified_titles_display,
            'qualified_has_more': len(qualified_titles) > 5,
        }

        final_patches.append(cover_letter)
        covered_series_ids.add(sid)
        series_covered_count += 1

    # Dedup cover letters by title
    cover_letters_by_title = {}
    non_cover = []
    for p in final_patches:
        if p.get('is_cover_letter'):
            title = p['title']
            if title not in cover_letters_by_title:
                cover_letters_by_title[title] = p
            elif (p['qualified_count'] + p['patch_count'] >
                  cover_letters_by_title[title]['qualified_count'] +
                  cover_letters_by_title[title]['patch_count']):
                cover_letters_by_title[title] = p
        else:
            non_cover.append(p)

    final_patches = non_cover + list(cover_letters_by_title.values())
    print(f"  Cover letter 替换: {len(cover_letters_by_title)} 个 series")
    return final_patches, len(cover_letters_by_title)


def format_cover_letter_entry(p):
    lines = []
    lines.append(
        f"**[SERIES] {p['title']}** "
        f"(cover letter, {p['qualified_count']}/{p['patch_count']} patches 达到代码量阈值)")
    lines.append(f"- 日期: {p['date']}")
    if p.get('date_end') and p['date_end'] != p['date']:
        lines.append(f"- 截止日期: {p['date_end']}")
    lines.append(f"- 状态: {p['status']}")
    lines.append(f"- 组织: {p['organization']}")
    lines.append(f"- 概括: {p['summary']}")
    if p.get('qualified_titles'):
        lines.append(f"- 达到阈值的 patches ({p['qualified_count']} 个，显示前 5):")
        for t in p['qualified_titles']:
            lines.append(f"  - {extract_base_title(t)}")
        if p.get('qualified_has_more'):
            lines.append(f"  - ... 及其他 {p['qualified_count'] - 5} 个 patch")
    lines.append(f"- 来源: {p['url']}")
    return '\n'.join(lines) + '\n\n'


def generate_report(patches, start_date, end_date):
    filtered = [p for p in patches if start_date <= p['date'] <= end_date]

    merged = [p for p in filtered if p['status'] == '已合入']
    discussion = [p for p in filtered if p['status'] == '社区讨论中']

    org_stats = defaultdict(list)
    for p in filtered:
        org_stats[p['organization']].append(p)

    subsystem_stats = defaultdict(list)
    for p in filtered:
        subsystem_stats[p['subsystem']].append(p)

    total_count = len(filtered)
    disc_pct = len(discussion) * 100 / total_count if total_count > 0 else 0
    merged_pct = len(merged) * 100 / total_count if total_count > 0 else 0

    report = f"""# Linux IOMMU 子系统 Patch 追踪报告

## 报告信息

- **数据来源**: patchwork.kernel.org (全局搜索, q=iommu)
- **生成日期**: {datetime.now().strftime('%Y-%m-%d')}
- **报告日期范围**: {start_date} 至 {end_date}
- **作者**: {AUTHOR}
- **仓库**: {GITHUB_REPO}

---

## 统计概览

### 按状态分类

| 状态 | 数量 | 占比 |
|------|------|------|
| 社区讨论中 | {len(discussion)} | {disc_pct:.1f}% |
| 已合入 | {len(merged)} | {merged_pct:.1f}% |
| **总计** | **{total_count}** | 100% |

### 按组织分类

| 组织 | 数量 | 占比 |
|------|------|------|
"""

    for org, patches_list in sorted(org_stats.items(), key=lambda x: len(x[1]),
                                    reverse=True):
        pct = len(patches_list) * 100 / total_count if total_count > 0 else 0
        report += f"| {org} | {len(patches_list)} | {pct:.1f}% |\n"

    report += f"""
### 按子系统分类

| 子系统 | 数量 | 占比 |
|--------|------|------|
"""

    for subsystem, patches_list in sorted(subsystem_stats.items(),
                                          key=lambda x: len(x[1]), reverse=True):
        pct = len(patches_list) * 100 / total_count if total_count > 0 else 0
        report += f"| {subsystem} | {len(patches_list)} | {pct:.1f}% |\n"

    # 已合入
    report += """
---

## 已合入 patches

"""
    merged_by_subsystem = defaultdict(list)
    for p in merged:
        merged_by_subsystem[p['subsystem']].append(p)

    if merged:
        for subsystem in sorted(merged_by_subsystem.keys(),
                                key=lambda x: len(merged_by_subsystem[x]),
                                reverse=True):
            patches_list = merged_by_subsystem[subsystem]
            report += f"### {subsystem} ({len(patches_list)} patches)\n\n"
            org_groups = defaultdict(list)
            for p in patches_list:
                org_groups[p['organization']].append(p)
            for org in sorted(org_groups.keys(),
                              key=lambda x: len(org_groups[x]), reverse=True):
                org_patches = org_groups[org]
                report += f"#### {org} ({len(org_patches)} patches)\n\n"
                for p in sorted(org_patches, key=lambda x: x['date'], reverse=True):
                    if p.get('is_cover_letter'):
                        report += format_cover_letter_entry(p)
                    else:
                        report += f"**{p['title']}**\n"
                        report += f"- 日期: {p['date']}\n"
                        report += f"- 状态: {p['status']}\n"
                        report += f"- 组织: {p['organization']}\n"
                        report += f"- 概括: {p['summary']}\n"
                        report += f"- 来源: {p['url']}\n\n"
    else:
        report += "暂无已合入的 patch。\n\n"

    # 社区讨论中
    report += """
---

## 社区讨论中 patches

"""
    discussion_by_subsystem = defaultdict(list)
    for p in discussion:
        discussion_by_subsystem[p['subsystem']].append(p)

    for subsystem in sorted(discussion_by_subsystem.keys(),
                            key=lambda x: len(discussion_by_subsystem[x]),
                            reverse=True):
        patches_list = discussion_by_subsystem[subsystem]
        report += f"### {subsystem} ({len(patches_list)} patches)\n\n"
        org_groups = defaultdict(list)
        for p in patches_list:
            org_groups[p['organization']].append(p)
        for org in sorted(org_groups.keys(),
                          key=lambda x: len(org_groups[x]), reverse=True):
            org_patches = org_groups[org]
            report += f"#### {org} ({len(org_patches)} patches)\n\n"
            for p in sorted(org_patches, key=lambda x: x['date'], reverse=True):
                if p.get('is_cover_letter'):
                    report += format_cover_letter_entry(p)
                else:
                    report += f"**{p['title']}**\n"
                    report += f"- 日期: {p['date']}\n"
                    report += f"- 状态: {p['status']}\n"
                    report += f"- 组织: {p['organization']}\n"
                    report += f"- 概括: {p['summary']}\n"
                    report += f"- 来源: {p['url']}\n\n"

    report += f"""
---

## 项目说明

本项目用于追踪 Linux 内核 IOMMU (Input-Output Memory Management Unit) 子系统的
patch 提交情况。

### 功能特性

1. **IOMMU 相关性过滤**: 通过 subject prefix 白名单/黑名单识别 drivers/iommu 相关 patch
2. **多版本去重**: 按 base title 跨 series 去重，只保留最新版本
3. **代码量过滤**: 移除类 < 200 行、修复/新增类 < 100 行的小修改自动过滤
4. **Cover Letter 展示**: 多 patch 系列只要有一个达到代码阈值，就用 cover letter 代表
5. **按组织分类**: 按贡献者邮箱域名归类到企业/组织
6. **按子系统分类**: 按 IOMMU 内部驱动模块分类
7. **中文概括**: 每个 patch 提供至少 50 字的中文描述

### IOMMU 子系统说明

| 子系统 | 说明 |
|--------|------|
| Intel VT-d | Intel 虚拟化技术定向 I/O (DMA remapping, IRQ remapping) |
| AMD IOMMU | AMD I/O 虚拟化技术 (AMD-Vi) |
| ARM SMMUv3 | ARM 系统 MMU 第三代 (PCIe ATS/PRI 支持) |
| ARM SMMU (v1/v2) | ARM 系统 MMU 第一/二代 (包括 Qualcomm 实现) |
| ARM SMMU Acceleration | ARM SMMUv3 硬件加速命令队列 (NVIDIA Tegra241 CMDQV) |
| RISC-V IOMMU | RISC-V 架构 IOMMU 驱动 |
| IOMMUFD | 基于文件描述符的 IOMMU 用户空间接口 |
| IOMMU DMA-API | IOMMU 与 DMA 映射 API 的集成层 |
| IOMMU I/O Page Table | IOMMU 页表管理 (io-pgtable 库) |
| IOMMU Pages | 物理内存页分配与 IOMMU 映射管理 |
| IOMMUPT | IOMMU 页表遍历与操作框架 |
| Intel IOMMU Accelerator | Intel IOMMU 硬件加速器支持 |
| IOMMU SVA/SVM | 共享虚拟地址/共享虚拟内存 (PASID, PRI) |

### IOMMU 子系统简介

IOMMU (Input-Output Memory Management Unit) 是连接设备与内存总线的硬件单元，
提供地址转换、内存保护和设备隔离功能。主要应用场景：

- **设备直通/虚拟化**: 将 PCI 设备直接分配给虚拟机 (VFIO 依赖 IOMMU)
- **DMA 地址转换**: 将设备可见的 IOVA 转换为物理地址
- **内存保护**: 防止设备访问未授权的内存区域
- **中断重映射**: 将设备中断重定向到正确的 CPU/虚拟机

---

**作者**: {AUTHOR}
**项目仓库**: {GITHUB_REPO}
**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

"""
    return report, filtered


def save_data(patches, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    with open(f'{output_dir}/patches_data.json', 'w', encoding='utf-8') as f:
        json.dump(patches, f, indent=2, ensure_ascii=False)
    metadata = {
        'total': len(patches),
        'generated_at': datetime.now().isoformat(),
        'author': AUTHOR,
        'source': 'patchwork.kernel.org (global search, q=iommu)',
        'date_range': f'{DEFAULT_START_DATE} to {DEFAULT_END_DATE}'
    }
    with open(f'{output_dir}/metadata.json', 'w', encoding='utf-8') as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)


def fetch_all_patches(since_date, output_path='patchwork_data/all_patches.json'):
    """从 patchwork.kernel.org 全局搜索获取 IOMMU 相关全部 patch"""
    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)

    all_patches = []
    url = (f'https://patchwork.kernel.org/api/patches/'
           f'?q={SEARCH_QUERY}&since={since_date}&per_page=100')
    page = 0

    while url:
        page += 1
        print(f'  正在获取第 {page} 页... (已获取 {len(all_patches)} 个 patch)')
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        all_patches.extend(data)

        link = resp.headers.get('Link', '')
        m = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = m.group(1) if m else None

    with open(output_path, 'w') as f:
        json.dump(all_patches, f, indent=2)

    dates = [p.get('date', '')[:10] for p in all_patches if p.get('date')]
    if dates:
        print(f'  完成: {len(all_patches)} 个 patch，日期范围 {min(dates)} 至 {max(dates)}')
    return all_patches


# ============== 主程序 ==============
if __name__ == '__main__':
    import sys

    print("=" * 60)
    print("Linux IOMMU Patches Tracker - 数据处理")
    print("=" * 60)

    skip_fetch = '--skip-fetch' in sys.argv
    force_refetch = '--force-refetch' in sys.argv
    data_file = 'patchwork_data/all_patches.json'

    if (not os.path.exists(data_file)) or force_refetch:
        print(f"\n[0/7] 从 patchwork.kernel.org 全局搜索获取 IOMMU patches 数据...")
        since_date = f"{DEFAULT_START_DATE}T00:00:00"
        fetch_all_patches(since_date, data_file)
    elif skip_fetch:
        print(f"\n[0/7] 跳过数据获取，使用现有数据")
    else:
        print(f"\n[0/7] 使用现有数据文件: {data_file}（使用 --force-refetch 重新获取）")

    print("\n[1/7] 加载 patches 数据...")
    with open(data_file, 'r', encoding='utf-8') as f:
        raw_data = json.load(f)
    patches = raw_data if isinstance(raw_data, list) else raw_data.get('patches', [])
    print(f"  加载了 {len(patches)} 个原始 patches")

    print("\n[2/7] 处理 patches 数据（过滤非 IOMMU 相关）...")
    processed, iommu_filtered = process_patches(patches)
    print(f"  处理了 {len(processed)} 个 IOMMU patches（过滤掉 {iommu_filtered} 个非 IOMMU 相关）")

    print("\n[3/7] 按 base title 跨 series 去重...")
    deduplicated = deduplicate_by_series(processed)
    print(f"  去重后剩余 {len(deduplicated)} 个 patches")

    print("\n[4/7] 获取 patch 代码变更量并过滤...")
    pre_filter_patches = list(deduplicated)
    patch_ids_to_fetch = [p['id'] for p in deduplicated if p.get('id')]
    if patch_ids_to_fetch:
        line_counts = fetch_patch_line_counts(patch_ids_to_fetch)
        deduplicated, code_filtered = filter_by_code_lines(deduplicated, line_counts)
        print(f"  代码量过滤后剩余 {len(deduplicated)} 个 patches（过滤掉 {len(code_filtered)} 个小修改）")
    else:
        code_filtered = []

    print("\n[5/7] 应用 cover letter 逻辑...")
    deduplicated, series_covered = apply_cover_letters(deduplicated, code_filtered,
                                                       pre_filter_patches)
    print(f"  Cover letter 后共 {len(deduplicated)} 个条目")

    print("\n[6/7] 生成报告...")
    report, filtered_patches = generate_report(deduplicated, DEFAULT_START_DATE,
                                               DEFAULT_END_DATE)
    print(f"  报告包含 {len(filtered_patches)} 个条目")

    print("\n[7/7] 保存数据...")
    save_data(deduplicated, OUTPUT_DIR)
    with open(f'{OUTPUT_DIR}/REPORT.md', 'w', encoding='utf-8') as f:
        f.write(report)

    print("\n" + "=" * 60)
    print("完成!")
    print(f"  - 原始 patches: {len(patches)}")
    print(f"  - 过滤非 IOMMU: {iommu_filtered} 个")
    print(f"  - 代码量过滤: {len(code_filtered)} 个小修改被过滤")
    print(f"  - 最终 patches: {len(deduplicated)}")
    print(f"  - 数据: {OUTPUT_DIR}/patches_data.json")
    print(f"  - 报告: {OUTPUT_DIR}/REPORT.md")
    print("=" * 60)
