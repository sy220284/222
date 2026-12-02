# SPDX-License-Identifier: GPL-3.0
# Direct selected numerical threshold methods from HuaYaoAI/FinGenius@2133a03a72e0064393b2661957b3f37253d1dd4f src/tool/chip_analysis.py.
# Other upstream methods contain invented defaults, unsupported institutional attribution and errors; not invoked.
class ChipThresholds:
    def _evaluate_trapped_depth(self, trapped_ratio: float) -> str:
        """评估套牢深度"""
        if trapped_ratio < 20:
            return "轻度套牢"
        elif trapped_ratio < 40:
            return "中度套牢"
        elif trapped_ratio < 60:
            return "重度套牢"
        else:
            return "深度套牢"

    def _evaluate_selling_pressure(self, trapped_ratio: float) -> str:
        """评估抛售压力"""
        if trapped_ratio < 30:
            return "抛压较小"
        elif trapped_ratio < 60:
            return "抛压中等"
        else:
            return "抛压较大"

    def _evaluate_concentration_level(self, concentration: float) -> str:
        """评估集中度水平"""
        if concentration < 15:
            return "高度集中"
        elif concentration < 25:
            return "中度集中"
        elif concentration < 35:
            return "较为分散"
        else:
            return "高度分散"
