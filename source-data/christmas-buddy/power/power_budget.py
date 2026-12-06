#!/usr/bin/env python3
"""Christmas Buddy V1 电源预算模型 v2.1（B7-E：把线缆与并发场景纳入真实压降链）。

v2 与 v1 的差异（为什么必须重做）：
- v1 假设 F2=1.5A hold 且 LED 满白 1.32A“仅校核”；B7 按 datasheet 降额后发现
  F2@50°C 只有 1.17A < 1.32A → 已改选 SL1206200（50°C 1.5A）。
- v1 没有主轨开关压降链；B6/B7 引入 TPS22965（16mΩ，受控斜率）后，
  必须逐场景计算“适配器 4.75V 最低线 → TPS563201 输入”的压降。
- v1 的浪涌是“计划值”；现在可以用 TPS22965 官方斜率公式定量计算。
- MOS 栅极 RC 不再被当作输出上升时间/浪涌实测——v1 的隐含说法在 v2 显式废除。

v2.1 的差异（B7-E 独立复核，2026-12-02）：
- v2 的压降链只有“连接器+板内走线 40mΩ”，**不含 USB-C 线缆**；真实 0.5m 20AWG
  线缆往返约 33mΩ，加连接器约 45mΩ。线缆是 5V/3A 架构里最大的单一项，必须进模型。
- v2 只把 ESP32 TX 放进“thinking”，却把“全白+扩展+功放峰值”标成 2876mA
  “条件支持”；全白+扩展+功放峰值+WiFi TX 实际 3112mA，已超 3A。
- v2 只校核 TPS563201 的 4.5V，未校核 Pi 的 5V 输入下限；Pi 是直接挂 5V_MAIN
  的负载，不能只看 buck。Pi 官方 brief 只写“5V/2.5A”未给容差，本模型按
  USB 5V−5%=4.75V 做保守 HOLD，首板实测欠压阈值。
- PTC/开关的 Rmax 是 25°C 值；50°C 温度系数未取得，本模型给 1.0/1.5/2.0 敏感性，
  不把 25°C 值冒充 50°C 实测。
- “实测”只指本机/本团队实测；第三方实测与官方区间一律标 plan，避免把引用当自测。

三分法：official=官方资料，measured=本机实测观察，plan=计划/推测/第三方数据（必须验证）。
输出：budget.json + budget.md。
运行：python3 source-data/christmas-buddy/power/power_budget.py
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path

VIEW_DATE = "2026-12-02"
SCHEMA_VERSION = "power-budget/2.1"
PRODUCT = "christmas-buddy-v1"


@dataclass
class Param:
    name: str
    value: float
    unit: str
    source_kind: str          # official / measured / plan
    source: str
    note: str = ""


P = {
    # --- 适配器（primary 过流保护）---
    "adapter_v_min": Param("适配器最低输出（5V−5%）", 4.75, "V", "official",
        "USB Type-C 规范：VBUS 5V ±5%；认证 5V/3A 适配器按此下限", ""),
    "adapter_i_max": Param("适配器限流额定", 3000, "mA", "plan",
        "BOM B27：外置认证 5V/3A USB-C 适配器；实际 CC Rp 广告值需 CC 透明头实测（未证义务）", ""),
    "usbcc_i": Param("板载 USB-C 母座额定", 5000, "mA", "official",
        "LCSC C165948 TYPE-C-31-M-12：16P/5A class", ""),
    "cable_3a": Param("要求 C-C 线材 ≥3A 额定", 3000, "mA", "plan",
        "采购只接受 e-marked 3A/60W C-C 线；B7 旧句“非 e-marked 亦可承载 3A”未找到规范依据，不得据此放行",
        "线材长度/线规/实测压降是硬约束（见 cable_mohm）"),
    "cable_mohm": Param("C-C 线缆+两端连接器估阻（0.5m 20AWG）", 45, "mΩ", "plan",
        "20AWG 铜 33.3mΩ/m × 往返 1.0m = 33.3mΩ，加两端连接器约 12mΩ；"
        "0.5m 18AWG≈25mΩ、1m 22AWG≈106mΩ——用 sensitivity 表",
        "首板用毫欧计/四线法实测；线缆是 5V 压降最大单项"),

    # --- Pi Zero 2 W ---
    "pi_idle_ma": Param("Pi 待机（无头 WiFi on）", 140, "mA", "plan",
        "官方 product brief 区间 + 第三方（Jeff Geerling）实测 0.5–0.8W 取上限；非本机实测",
        "B7 实测轮复核"),
    "pi_typ_ma": Param("Pi 典型（音频流+云 API）", 320, "mA", "plan",
        "idle 与 stress 第三方实测区间内插；非本机实测", ""),
    "pi_peak_ma": Param("Pi 峰值（4 核+WiFi TX）", 520, "mA", "plan",
        "第三方 stress 四核 ≈2.3–2.6W → 460–520mA 取上限；非本机实测", ""),
    "pi_inrush_ma": Param("Pi 启动浪涌（≤150ms）", 1000, "mA", "plan",
        "社区实测典型值；PTC 热惯性（秒级）不会因此误动作", "首板实测义务"),
    "pi_v_min": Param("Pi 5V 输入保守下限", 4.75, "V", "plan",
        "USB 5V−5%；Pi Zero 2 W product brief 只写“5V DC 2.5A”未给容差，"
        "故这是保守 HOLD 而非官方保证", "首板实测 Pi 欠压/降频阈值；不足则改 5.1V 适配器或更短线"),

    # --- ESP32-S3（3V3 轨）---
    "esp_sleep_ma": Param("ESP32 modem-sleep", 20, "mA", "official",
        "Espressif ESP32-S3 datasheet", ""),
    "esp_tx_ma": Param("ESP32 WiFi TX 峰值", 345, "mA", "official",
        "ESP32-S3 datasheet（LCSC C2913204 属性 355mA 同级）", ""),

    # --- 麦克风 ICS-43434（3V3 轨）---
    "mic_ma": Param("ICS-43434 @3.3V", 0.8, "mA", "plan",
        "datasheet DS-000069 只给 VDD=1.8V：490/550µA；3.3V 未给 → plan 0.8mA", "首板实测校核"),

    # --- 功放 MAX98357A ---
    "amp_avg_1w_ma": Param("功放平均（1W 上限，η≈0.7）", 290, "mA", "plan",
        "1W/(0.7×5V)=286mA；V1 软件限 1W", ""),
    "amp_peak_1w_ma": Param("功放峰值（1W，波形因数）", 400, "mA", "plan",
        "峰值≈2.8× 平均（正弦包络）", ""),
    "amp_full_3w_ma": Param("功放满功率 3W（硬件可能、软件禁止）", 850, "mA", "plan",
        "3.2W/(0.9×5V)? 保守 3W/(0.7×5V)=857mA", "异常满载场景用；无硬件限幅——固件义务"),

    # --- LED（SK6812）---
    "led_white_ma": Param("单颗全白", 60, "mA", "official",
        "Worldsemi SK6812 datasheet 60mA max", ""),
    "led_n_main": Param("主灯组颗数（眼 2×9 + 星 4，经 F2）", 22, "颗", "plan",
        "产品需求", ""),
    "led_n_ext": Param("扩展树灯颗数（经 F3，V1 DNP）", 10, "颗", "plan",
        "B23/B24；J8 DNP 仍留焊盘", ""),
    "led_soft_cap": Param("软件亮度帽（常规）", 0.6, "ratio", "plan",
        "饱和色 + ≤60% 占空", "固件义务；硬件不限制亮度"),

    # --- 电源链器件 ---
    "f1_hold50_ma": Param("F1 SL1206400 @50°C hold", 3000, "mA", "official",
        "TECHFUSE SL1206 降额表：25°C 4A → 50°C 3.0A", ""),
    "f2_hold50_ma": Param("F2 SL1206200 @50°C hold", 1500, "mA", "official",
        "TECHFUSE SL1206 降额表：25°C 2A → 50°C 1.5A", "B7 由 nSMD150（1.17A）修正"),
    "f3_hold50_ma": Param("F3 nSMD100 @50°C hold", 770, "mA", "official",
        "nSMD 降额表：25°C 1A → 50°C 0.77A", ""),
    "f1_r_max_mohm": Param("F1 R1max（25°C）", 16, "mΩ", "official",
        "SL1206400 datasheet R1max；50°C 温度系数曲线未取得", "不把 25°C 值冒充 50°C"),
    "sw_ron_max_mohm": Param("TPS22965 RON max（25°C）", 25, "mΩ", "official",
        "TI ZHCSA62B：16mΩ typ / 25mΩ max @VBIAS 5V；温度曲线未取得", "不把 25°C 值冒充 50°C"),
    "series_temp_factor": Param("F1+开关 R 的温度/老化放大系数", 1.0, "ratio", "plan",
        "基线 1.0 = datasheet Rmax@25°C；50°C 实际未知，sensitivity 给 1.0/1.5/2.0",
        "若实测/曲线显示 1.5×，正常最坏与全白裕量都会明显缩小"),
    "sw_tr_us": Param("TPS22965 tR（CT=1nF，VIN=5V）", 1869, "us", "official",
        "TI Table 1：CT=1000pF → 1869µs typ（公式 SR=0.39×CT+13.4 → 2.02ms，取保守 Table 值）", ""),
    "sw_i_max_ma": Param("TPS22965 连续/脉冲", 6000, "mA", "official",
        "6A 连续；8A 脉冲（<300µs，2% 占空比）", ""),
    "buck_v_min_rec": Param("TPS563201 推荐最低输入", 4.5, "V", "official",
        "TI SLVSD90B：推荐工作 4.5–17V；UVLO 3.4V typ（低于推荐仍可能工作，但失去规格保证）", ""),
    "buck_eff": Param("buck 效率（折算用）", 0.85, "ratio", "plan",
        "TPS563201 5V→3.3V 中载典型 80–90%", ""),
    "conn_trace_mohm": Param("板内连接器+走线+焊点估阻（不含线缆）", 40, "mΩ", "plan",
        "USB-C 母座触点 ~20mΩ + 板内走线/过孔估 20mΩ；不含线缆（见 cable_mohm）",
        "首板毫欧计实测校核"),
    "cbulk_uf": Param("5V_MAIN 上电容合计（C_BULK+C_IN+C_INHF+C_AMP×2）", 490.1, "uF",
        "plan", "470+10+0.1+10+0.1（标称设计合计，非官方数值）；470µF 铝电解 −20% 容差",
        "MLCC DC-bias 另计；不是实测"),
}

# ---- 压降链与最低输入电压（每个场景一条链，含线缆）----
def v_chain(i_ma: float, cable_mohm: float | None = None,
            temp_factor: float | None = None) -> dict:
    """适配器最低线 → F1 → TPS22965 → 板内走线 → 线缆 → 负载的压降。

    线缆放在最后只是记账顺序；对串联回路，压降与顺序无关。
    F1/开关乘 temp_factor（PTC/开关温度系数未知时的敏感性），板内走线/线缆不乘。
    """
    a = i_ma / 1000.0
    tf = P["series_temp_factor"].value if temp_factor is None else temp_factor
    cable = P["cable_mohm"].value if cable_mohm is None else cable_mohm
    f1 = a * P["f1_r_max_mohm"].value * tf / 1000.0
    sw = a * P["sw_ron_max_mohm"].value * tf / 1000.0
    ct = a * P["conn_trace_mohm"].value / 1000.0
    cb = a * cable / 1000.0
    vin = P["adapter_v_min"].value - f1 - sw - ct - cb
    return {"load_ma": round(i_ma), "cable_mohm": cable, "temp_factor": tf,
            "drop_f1_mv": round(f1 * 1000, 1),
            "drop_switch_mv": round(sw * 1000, 1),
            "drop_conn_mv": round(ct * 1000, 1),
            "drop_cable_mv": round(cb * 1000, 1),
            "drop_total_mv": round((f1 + sw + ct + cb) * 1000, 1),
            "vin_min_v": round(vin, 3),
            "buck_margin_mv": round((vin - P["buck_v_min_rec"].value) * 1000),
            "pi_margin_mv": round((vin - P["pi_v_min"].value) * 1000)}


def v5_of_3v3(ma: float) -> float:
    return ma * 3.3 / 5.0 / P["buck_eff"].value


V3V3_FULL = P["esp_tx_ma"].value + P["mic_ma"].value + 5.0          # 350.8mA
V5_3V3 = v5_of_3v3(V3V3_FULL)                                       # ≈272mA

SCENARIOS = {
    "boot":       dict(name="开机（浪涌 150ms 内）", pi=1000, amp=0, led=100,
                       note="Pi 浪涌由 C_BULK+PTC 热惯性承担；LED 初始化暗色"),
    "boot_steady": dict(name="开机稳态", pi=520, amp=0, led=100),
    "idle":       dict(name="待机", pi=140, amp=0, led=40),
    "listening":  dict(name="聆听", pi=320, amp=0, led=200),
    "thinking":   dict(name="思考（ESP TX 突发）", pi=320, amp=0, led=150, esp3v3=P["esp_tx_ma"].value),
    "speaking":   dict(name="应答（1W 上限）", pi=320, amp=P["amp_avg_1w_ma"].value, led=200),
    "magic":      dict(name="魔法灯效（软件 60% 帽 + 1W）", pi=320, amp=P["amp_avg_1w_ma"].value,
                       led=round(1320 * P["led_soft_cap"].value)),
    "magic_tx":   dict(name="魔法灯效 + 1W + WiFi TX 同时（固件应串行化）",
                       pi=320, amp=P["amp_avg_1w_ma"].value,
                       led=round(1320 * P["led_soft_cap"].value), esp3v3=P["esp_tx_ma"].value),
    "full_white_audio_off": dict(name="主灯组全白 + 功放静音（扩展关）",
                       pi=P["pi_peak_ma"].value, amp=0, led=1320, support="limit_check"),
    "full_white": dict(name="主灯组全白 + 1W 峰值（22 颗，扩展关）",
                       pi=P["pi_peak_ma"].value, amp=P["amp_peak_1w_ma"].value, led=1320,
                       support="limit_check"),
    "full_white_tx": dict(name="主灯组全白 + 1W 峰值 + WiFi TX",
                       pi=P["pi_peak_ma"].value, amp=P["amp_peak_1w_ma"].value, led=1320,
                       esp3v3=P["esp_tx_ma"].value, support="limit_check"),
    "full_white_ext": dict(name="全白+扩展+功放峰值（不含 WiFi TX）",
                       pi=P["pi_peak_ma"].value, amp=P["amp_peak_1w_ma"].value, led=1920,
                       support="limit_check"),
    "full_white_ext_tx": dict(name="全白+扩展+功放峰值+WiFi TX（真实最坏并发）",
                       pi=P["pi_peak_ma"].value, amp=P["amp_peak_1w_ma"].value, led=1920,
                       esp3v3=P["esp_tx_ma"].value, support="limit_check"),
    "amp_fault": dict(name="功放异常满功率 3W（软件必须禁止）",
                       pi=P["pi_typ_ma"].value, amp=P["amp_full_3w_ma"].value, led=480,
                       support="unsupported_software"),
}


def verdict_of(rail_5v_ma: float, vin_min_v: float) -> str:
    if rail_5v_ma > P["adapter_i_max"].value:
        return "unsupported_adapter"
    if vin_min_v < P["buck_v_min_rec"].value:
        return "unsupported_buck"
    if vin_min_v < P["pi_v_min"].value:
        return "conditional_pi_hold"
    return "supported"


rows = {}
for key, sc in SCENARIOS.items():
    esp3v3 = sc.get("esp3v3", P["esp_sleep_ma"].value if key == "idle" else 40)
    v3v3 = esp3v3 + P["mic_ma"].value + 5.0
    total5 = sc["pi"] + sc["amp"] + sc["led"] + v5_of_3v3(v3v3)
    vc = v_chain(total5)
    verdict = verdict_of(total5, vc["vin_min_v"])
    if sc.get("support") == "unsupported_software":
        verdict = "unsupported_software"
    rows[key] = {**sc, "support": sc.get("support", "computed"), "verdict": verdict,
                 "esp_3v3": esp3v3, "rail_3v3_ma": round(v3v3, 1),
                 "rail_5v_ma": round(total5, 1), "power_w": round(total5 / 1000 * 5, 2),
                 "vchain": vc}

REGULAR_WORST = max(rows[k]["rail_5v_ma"] for k in (
    "boot_steady", "idle", "listening", "thinking", "speaking", "magic", "magic_tx"))
FULL_WHITE = rows["full_white"]
# 显式"硬件极限组合"：全白+扩展 + 功放满功率 + Pi 峰值 同时发生——只有固件帽能禁止
ALL_MAX_MA = round(P["pi_peak_ma"].value + P["amp_full_3w_ma"].value + 1920 + V5_3V3)
UNSUPPORTED_COMBOS = [{
    "name": "全白+扩展+功放满功率+Pi 峰值",
    "rail_5v_ma": ALL_MAX_MA,
    "reason": f"{ALL_MAX_MA}mA > 适配器 3000mA 且 > F1@50°C 3000mA——适配器限流会拉垮 5V 轨；"
              "亮度帽/音量帽/扩展口默认关（固件义务）",
}, {
    "name": "全白+扩展+功放峰值+WiFi TX（无 3W 异常）",
    "rail_5v_ma": rows["full_white_ext_tx"]["rail_5v_ma"],
    "reason": f"{rows['full_white_ext_tx']['rail_5v_ma']:.0f}mA > 适配器 3000mA；"
              f"即使适配器不限流，按 {P['cable_mohm'].value:.0f}mΩ 线缆的压降也会把 TPS563201 输入拉到 "
              f"{rows['full_white_ext_tx']['vchain']['vin_min_v']}V，低于 4.5V——固件必须禁止",
}]

# 浪涌（TPS22965 受控斜率）
C_BULK_MIN = P["cbulk_uf"].value * 0.8        # −20% 容差
inrush_a = C_BULK_MIN * 1e-6 * 5.0 / (P["sw_tr_us"].value * 1e-6)
# 修正（B7-D2）：470µF 在开关输出侧，充电电流由适配器提供（3A > 1.049A）；
# 不能用 11µF 输入电容单独承担——ΔV=I·t/C 会得到 178V，说明该假设不成立。
# 板内+线缆压降：F1 + TPS22965（乘温度系数）+ 连接/走线 + 线缆；适配器瞬态响应未计，首板实测。
R_BOARD_OHM = (P["f1_r_max_mohm"].value * P["series_temp_factor"].value
               + P["sw_ron_max_mohm"].value * P["series_temp_factor"].value
               + P["conn_trace_mohm"].value) / 1000.0
R_TOTAL_OHM = R_BOARD_OHM + P["cable_mohm"].value / 1000.0
vin_dip_mv = round(inrush_a * R_TOTAL_OHM * 1000, 1)
BOOT_COMBINED_MA = round(rows["boot"]["rail_5v_ma"] + inrush_a * 1000, 1)
BOOT_COMBINED_VIN = round(P["adapter_v_min"].value - BOOT_COMBINED_MA / 1000.0 * R_TOTAL_OHM, 3)
BOOT_COMBINED_MARGIN = round((BOOT_COMBINED_VIN - P["buck_v_min_rec"].value) * 1000)
SW_LOSS_FULL_WHITE_MW = round((FULL_WHITE["rail_5v_ma"] / 1000.0) ** 2
                              * P["sw_ron_max_mohm"].value / 1000.0 * 1000, 1)
SW_LOSS_3A_MW = round(3.0 ** 2 * P["sw_ron_max_mohm"].value / 1000.0 * 1000, 1)
ADAPTER_MAX_VCHAIN = v_chain(3000)

# ---- 线缆/温度敏感性（不把基线 45mΩ、25°C Rmax 当成唯一真相）----
SENS_CABLES = [25, 45, 70, 106]      # 0.5m 18AWG / 0.5m 20AWG / 0.7m 22AWG / 1m 22AWG
SENS_TEMPS = [1.0, 1.5, 2.0]         # F1+开关 R 相对 25°C Rmax 的放大
SENS_KEYS = ["magic", "magic_tx", "full_white_audio_off",
             "full_white", "full_white_tx", "full_white_ext_tx"]
sensitivity = []
for key in SENS_KEYS:
    load = rows[key]["rail_5v_ma"]
    for cable in SENS_CABLES:
        for tf in SENS_TEMPS:
            vc = v_chain(load, cable, tf)
            sensitivity.append({
                "scenario": key, "load_ma": round(load),
                "cable_mohm": cable, "temp_factor": tf,
                "vin_min_v": vc["vin_min_v"],
                "buck_margin_mv": vc["buck_margin_mv"],
                "pi_margin_mv": vc["pi_margin_mv"],
            })

# 在“适配器最低线 4.75V、buck 最低 4.5V”下，不同线缆/温度允许的最大持续电流。
max_current = []
for cable in SENS_CABLES:
    for tf in SENS_TEMPS:
        r_ohm = (P["f1_r_max_mohm"].value * tf + P["sw_ron_max_mohm"].value * tf
                 + P["conn_trace_mohm"].value + cable) / 1000.0
        max_current.append({
            "cable_mohm": cable, "temp_factor": tf,
            "r_total_mohm": round(r_ohm * 1000, 1),
            "i_max_ma_at_buck_4v5": round((P["adapter_v_min"].value
                                           - P["buck_v_min_rec"].value) / r_ohm * 1000),
        })

checks = []
limits = []


def check(name, ok, detail):
    checks.append({"check": name, "result": "PASS" if ok else "FAIL", "detail": detail})


def limit(name, ok, detail, hold=False):
    limits.append({"check": name, "result": "PASS" if ok else ("HOLD" if hold else "LIMIT"),
                   "detail": detail})


# ---- 模型一致性/额定值（FAIL 表示模型或选型自相矛盾）----
check("F2@50°C ≥ 主灯组全白（1.32A）", P["f2_hold50_ma"].value >= 1320,
      f"{P['f2_hold50_ma'].value:.0f}mA ≥ 1320mA（v1 的 nSMD150 1.17A 不满足 → 已改 SL1206200）")
check("F3@50°C ≥ 扩展灯（0.6A）", P["f3_hold50_ma"].value >= 600,
      f"{P['f3_hold50_ma'].value:.0f}mA ≥ 600mA")
check("F1@50°C ≥ 全白并发（不含扩展）", P["f1_hold50_ma"].value >= FULL_WHITE["rail_5v_ma"],
      f"{P['f1_hold50_ma'].value:.0f}mA vs 全白并发 {FULL_WHITE['rail_5v_ma']:.0f}mA")
check("常规最坏 ×1.5 ≤ 适配器 3A", REGULAR_WORST * 1.5 <= 3000,
      f"{REGULAR_WORST:.0f}mA ×1.5 = {REGULAR_WORST * 1.5:.0f}mA")
check("全白并发 ≤ 适配器 3A", FULL_WHITE["rail_5v_ma"] <= 3000,
      f"{FULL_WHITE['rail_5v_ma']:.0f}mA ≤ 3000mA")
check("全白+扩展（不含 TX）≤ 适配器 3A", rows["full_white_ext"]["rail_5v_ma"] <= 3000,
      f"{rows['full_white_ext']['rail_5v_ma']:.0f}mA ≤ 3000mA")
check("全白+扩展+TX 已登记为不支持", rows["full_white_ext_tx"]["rail_5v_ma"] > 3000,
      f"{rows['full_white_ext_tx']['rail_5v_ma']:.0f}mA > 3000mA；不是可工作点")
check("3V3 轨 ≥ ESP32 TX + 麦 + 杂项", 500 >= V3V3_FULL,
      f"{V3V3_FULL:.1f}mA ≤ 500mA（Espressif 建议轨容量）")
check("TPS22965 连续额定 ≥ 全白并发", P["sw_i_max_ma"].value >= FULL_WHITE["rail_5v_ma"],
      f"6000mA ≥ {FULL_WHITE['rail_5v_ma']:.0f}mA")
check("受控斜率浪涌 ≤ TPS22965 连续额定", inrush_a * 1000 <= P["sw_i_max_ma"].value,
      f"C_bulk(min)={C_BULK_MIN:.0f}µF × 5V / tR={P['sw_tr_us'].value}µs → {inrush_a * 1000:.0f}mA")
check("浪涌峰值 ≤ 适配器 3A", inrush_a * 1000 <= P["adapter_i_max"].value,
      f"{inrush_a * 1000:.0f}mA ≤ 3000mA；浪涌由适配器提供，不由 11µF 输入电容单独承担")
check("开机 + 470µF 浪涌 ≤ 适配器 3A", BOOT_COMBINED_MA <= P["adapter_i_max"].value,
      f"Pi 启动 {rows['boot']['rail_5v_ma']:.0f}mA + 浪涌 {inrush_a * 1000:.0f}mA = "
      f"{BOOT_COMBINED_MA:.0f}mA（保守叠加）")
check("TPS22965 全白功耗（计算）", SW_LOSS_FULL_WHITE_MW <= 250,
      f"I²×RON(max) = {FULL_WHITE['rail_5v_ma'] / 1000:.3f}²×25mΩ = "
      f"{SW_LOSS_FULL_WHITE_MW}mW（3A 满限 {SW_LOSS_3A_MW}mW；θJA/温升未实测）")
check("C_OUT DC-bias 保守有效值 ≥20µF", 2 * 22 * 0.5 >= 20,
      "2×22µF×50%（DC-bias 保守假设）=22µF ≥20µF；曲线未取得——首板/选型轮复核")
check("USB-C 母座/线材 ≥ 适配器 3A", P["usbcc_i"].value >= 3000 and P["cable_3a"].value >= 3000,
      f"母座 {P['usbcc_i'].value}mA、线材 {P['cable_3a'].value}mA ≥ 适配器 3000mA；"
      "实际 CC Rp 广告、e-marker 与线材压降仍需透明头/毫欧实测")
check("硬件极限组合已登记为不支持", ALL_MAX_MA > 3000,
      f"全白+扩展+功放满功率+Pi 峰值 = {ALL_MAX_MA}mA > 3000mA；"
      "固件帽（亮度≤60%、音量≤1W、扩展口默认关）必须落地并在 M2 验收")

# ---- 设计裕量（LIMIT 表示与真实需求冲突，需改设计/固件/线缆；HOLD 表示缺实测）----
limit("正常最坏 magic_tx 最低线 ≥ TPS563201 4.5V",
      rows["magic_tx"]["vchain"]["vin_min_v"] >= P["buck_v_min_rec"].value,
      f"4.75V − {rows['magic_tx']['vchain']['drop_total_mv']}mV = "
      f"{rows['magic_tx']['vchain']['vin_min_v']}V（裕量 {rows['magic_tx']['vchain']['buck_margin_mv']}mV，"
      "含 45mΩ 线缆；首板实测义务）")
limit("全白+功放 最低线 ≥ TPS563201 4.5V",
      FULL_WHITE["vchain"]["vin_min_v"] >= P["buck_v_min_rec"].value,
      f"4.75V − {FULL_WHITE['vchain']['drop_total_mv']}mV = {FULL_WHITE['vchain']['vin_min_v']}V；"
      "全白+1W 不是 4.75V 最低线下的可工作点")
limit("全白+功放+TX 最低线 ≥ TPS563201 4.5V",
      rows["full_white_tx"]["vchain"]["vin_min_v"] >= P["buck_v_min_rec"].value,
      f"{rows['full_white_tx']['vchain']['vin_min_v']}V；WiFi TX 与全白/功放并发必须由固件串行化")
limit("全白+扩展+功放+TX 最低线 ≥ TPS563201 4.5V",
      rows["full_white_ext_tx"]["vchain"]["vin_min_v"] >= P["buck_v_min_rec"].value,
      f"{rows['full_white_ext_tx']['vchain']['vin_min_v']}V；这是明确不支持组合")
limit("开机+浪涌最低线 ≥ TPS563201 4.5V", BOOT_COMBINED_VIN >= P["buck_v_min_rec"].value,
      f"4.75V − {BOOT_COMBINED_MA:.0f}mA × {R_TOTAL_OHM * 1000:.0f}mΩ = {BOOT_COMBINED_VIN}V"
      f"（裕量 {BOOT_COMBINED_MARGIN}mV；适配器瞬态未计，首板示波器义务）")
limit("适配器 3A 满限输入 ≥ TPS563201 4.5V", ADAPTER_MAX_VCHAIN["vin_min_v"] >= P["buck_v_min_rec"].value,
      f"4.75V − {ADAPTER_MAX_VCHAIN['drop_total_mv']}mV = {ADAPTER_MAX_VCHAIN['vin_min_v']}V；"
      "3A 不是设计工作点，只是适配器限流点")
limit("Pi 5V 输入 ≥ 4.75V（保守假设）", False,
      "适配器最低线本身=4.75V，任何串联压降都会低于 4.75V；这不是可实现的保证。"
      "需首板实测 Pi 实际欠压阈值，或改用 5.1V 适配器；不能把 4.75V 当已通过", hold=True)

IPC_K, IPC_DT = 0.048, 10.0


def ipc_width(a: float) -> float:
    area = (a / (IPC_K * IPC_DT ** 0.44)) ** (1 / 0.725)
    return round(area / 1.4 * 0.0254 * 1.10, 2)


traces = {
    "5v_main": {"max_a": round(FULL_WHITE["rail_5v_ma"] / 1000, 2), "width_mm": ipc_width(FULL_WHITE["rail_5v_ma"] / 1000),
                "design": "主路径铺铜 ≥2mm 等效", "note": "USB-C→F1→TPS22965→分配"},
    "5v_led": {"max_a": 1.32, "width_mm": ipc_width(1.32), "design": "≥1.2mm 或铺铜", "note": "F2 后"},
    "5v_led_ext": {"max_a": 0.6, "width_mm": ipc_width(0.6), "design": "≥0.8mm", "note": "F3 后，V1 DNP"},
    "3v3": {"max_a": 0.5, "width_mm": ipc_width(0.5), "design": "≥0.8mm", "note": "buck→ESP32/麦/翻译器"},
}

out = {
    "schema": SCHEMA_VERSION, "product": PRODUCT, "view_date": VIEW_DATE,
    "supersedes": "power-budget/2.0（v2 缺线缆压降、全白+TX 并发、Pi 输入下限；本版修正）",
    "adapter": {"v_nom": 5.0, "v_min": 4.75, "i_max_ma": 3000,
                "note": "Type-C sink 5.1k Rd；3A 能力取决于适配器 Rp 广告与线材——CC 透明头实测义务"},
    "cable": {"mohm": P["cable_mohm"].value, "spec": "0.5m 20AWG e-marked 3A/60W C-C",
              "note": "0.5m 20AWG 往返 33.3mΩ + 两端连接器约 12mΩ；"
                      "更长/更细的线（1m 22AWG≈106mΩ）会使全白/3A 全部越限"},
    "pi_input": {"v_min_assumed": P["pi_v_min"].value,
                 "status": "HOLD",
                 "note": "Pi 官方 product brief 只写 5V/2.5A，未给容差；4.75V 是 USB 5V−5% "
                         "保守假设。适配器最低线本身=4.75V，任何串联压降都不满足——"
                         "需首板实测 Pi 欠压阈值或改 5.1V 适配器，不能写成已通过"},
    "params": {k: asdict(v) for k, v in P.items()},
    "rails": {
        "5V_IN": {"source": "USB-C VBUS", "protect": "D1 SMAJ5.0A + C_VBUS 10µF"},
        "5V_F": {"after": "F1 SL1206400（4A hold/50°C 3.0A）"},
        "5V_MAIN": {"after": "TPS22965（16mΩ，tR≈1.87ms，QOD 225Ω）", "bulk_uf": 470},
        "5V_LED": {"after": "F2 SL1206200（2A hold/50°C 1.5A）"},
        "5V_LED_EXT": {"after": "F3 nSMD100（1A hold/50°C 0.77A）", "v1": "DNP"},
        "3V3_MCU": {"source": "TPS563201 buck", "capacity_ma": 500},
    },
    "scenarios": rows,
    "regular_worst_5v_ma": REGULAR_WORST,
    "inrush": {"cap_min_uf": round(C_BULK_MIN, 1), "tr_us": P["sw_tr_us"].value,
               "peak_ma": round(inrush_a * 1000), "vin_dip_mv": vin_dip_mv,
               "r_board_mohm": round(R_BOARD_OHM * 1000, 1),
               "r_total_mohm": round(R_TOTAL_OHM * 1000, 1),
               "cable_mohm": P["cable_mohm"].value,
               "boot_combined_peak_ma": BOOT_COMBINED_MA,
               "boot_combined_vin_min_v": BOOT_COMBINED_VIN,
               "boot_combined_margin_mv": BOOT_COMBINED_MARGIN,
               "method": "TPS22965 官方斜率（Table 1）× 负载电容；浪涌由适配器提供；"
                         "压降 I×(F1+RON+板内连接/走线+线缆)，适配器瞬态未计——首板示波器义务",
               "input_cap_note": "不能用 11µF 输入电容按 ΔV=I·t/C 单独承担（会得到 178V）；"
                                 "470µF 在开关输出侧，充电电荷来自适配器 3A",
               "mos_gate_rc_note": "v1 曾隐含把栅极 RC≈10ms 当上升时间；B7 已废除：AO3401A 无受控斜率，"
                                   "该路径已由 TPS22965 替换，浪涌只认官方 tR"},
    "adapter_max_vchain": ADAPTER_MAX_VCHAIN,
    "switch_loss": {"full_white_mw": SW_LOSS_FULL_WHITE_MW, "at_3a_mw": SW_LOSS_3A_MW,
                    "ron_max_mohm": P["sw_ron_max_mohm"].value,
                    "note": "I²×RON(max) 计算；θJA/温升未实测，首板热像/热电偶义务"},
    "capacitance": {"c_out_nominal_uf": 44.0, "dc_bias_assumption": 0.5,
                    "c_out_effective_min_uf": 22.0, "required_uf": 20.0,
                    "status": "plan（DC-bias 曲线未取得）"},
    "unsupported_points": UNSUPPORTED_COMBOS,
    "trace_widths": traces,
    "checks": checks,
    "design_limits": limits,
    "sensitivity": sensitivity,
    "max_current": max_current,
    "obligations": [
        "适配器 Rp 广告 3A、线材 e-marker/3A、CC 透明头实测（采购/首板轮）",
        "线缆电阻 45mΩ 为 0.5m 20AWG 估计：首板四线法/毫欧计实测；更长/更细的线必须重算",
        "F2/F3 50°C trip 电流 datasheet 未给曲线：保持电流按降额表，trip 按 25°C 值保守使用",
        "conn_trace 40mΩ 与 F1/开关 25°C Rmax 均为估计/标称：首板实测；50°C 温度系数未取得",
        "全白/全白+扩展/3A 在 45mΩ 线缆下均低于 TPS563201 4.5V：不是可工作点；"
        "固件必须限制为魔法灯效 60% + 1W + 扩展关，并把 WiFi TX 与音频/全白串行化",
        "Pi 5V 输入 ≥4.75V 在适配器最低线 4.75V 下不可实现：首板实测 Pi 欠压阈值，必要时改 5.1V 适配器",
        "浪涌 1049mA 由适配器提供，板内+线缆压降为计算；适配器瞬态响应未计——首板示波器实测",
        "TPS22965 全白功耗 129.5mW 为 I²×RON 计算；θJA/温升未实测",
        "C_OUT 22µF DC-bias 降额曲线未取得：按 ≥50% 有效值保守通过（20µF 下限）",
        "功放 3W 满功率依赖固件音量帽：M2 状态机落实验收",
        "TPS563201 输出有效电容 ≥20µF 依赖 DC-bias；不足时加第三枚 22µF（布局预留位）",
    ],
}
base = Path(__file__).parent
(base / "budget.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

md = ["# Christmas Buddy V1 电源预算 v2.1（B7-E：线缆/并发/温度敏感性）", "",
      f"查看日期 {VIEW_DATE}｜取代 v2（v2 缺线缆压降、全白+TX 并发、Pi 输入下限）", "",
      "## 场景与最低输入电压链（适配器 4.75V 下限；含 45mΩ 线缆）", "",
      "| 场景 | Pi | 功放 | LED | 3V3轨 | 5V 合计 | F1 | 开关 | 板内 | 线缆 | VIN(min) | buck裕量 | Pi裕量 | 判定 |",
      "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for k, r in rows.items():
    vc = r["vchain"]
    md.append(f"| {r['name']} | {r['pi']} | {r['amp']} | {r['led']} | {r['rail_3v3_ma']} | "
              f"**{r['rail_5v_ma']}** | {vc['drop_f1_mv']}mV | {vc['drop_switch_mv']}mV | "
              f"{vc['drop_conn_mv']}mV | {vc['drop_cable_mv']}mV | **{vc['vin_min_v']}V** | "
              f"{vc['buck_margin_mv']}mV | {vc['pi_margin_mv']}mV | {r['verdict']} |")
md += ["", "## 线缆/温度敏感性：允许的最大持续电流", "",
       "在 4.75V 适配器最低线、TPS563201 4.5V 推荐最低输入下，串联电阻决定电流上限：", "",
       "| 线缆 | R总@1.0× | I_max@1.0× | R总@1.5× | I_max@1.5× | R总@2.0× | I_max@2.0× |",
       "|---|---|---|---|---|---|---|"]
for cable in SENS_CABLES:
    vals = {m["temp_factor"]: m for m in max_current if m["cable_mohm"] == cable}
    md.append(f"| {cable}mΩ | {vals[1.0]['r_total_mohm']}mΩ | **{vals[1.0]['i_max_ma_at_buck_4v5']}mA** | "
              f"{vals[1.5]['r_total_mohm']}mΩ | **{vals[1.5]['i_max_ma_at_buck_4v5']}mA** | "
              f"{vals[2.0]['r_total_mohm']}mΩ | **{vals[2.0]['i_max_ma_at_buck_4v5']}mA** |")
md += ["", "读数：45mΩ/1.0× 时最多约 1.98A；1.5× 时约 1.66A，正常最坏 magic_tx（"
       f"{rows['magic_tx']['rail_5v_ma']:.0f}mA）已贴边；2.0× 时不足。"
       "这就是为什么全白（2276mA）不是可工作点，而 60% 魔法灯效（1438mA）才是。", "",
       "## 保护链", "",
       "- 一次侧：适配器限流（primary）→ F1 SL1206400（后备，50°C 3.0A）→ D1 TVS。",
       "- 分轨：F2 SL1206200（LED，50°C 1.5A ≥ 全白 1.32A）；F3 nSMD100（扩展，50°C 0.77A ≥ 0.6A）。",
       "- 主轨开关：TPS22965 16mΩ/6A，CT=1nF → tR≈1.87ms；QOD 225Ω 关断放电（官方）。",
       "- 3V3：TPS563201，推荐输入 ≥4.5V；UVLO 3.4V 只是保护阈值不是工作保证。", "",
       "## 浪涌（受控斜率，非 RC 推断）", "",
       f"- C_bulk(min)={C_BULK_MIN:.0f}µF，tR={P['sw_tr_us'].value}µs → 峰值 {inrush_a * 1000:.0f}mA；"
       f"浪涌由适配器 3A 提供，压降 ≈{vin_dip_mv}mV（F1+RON+板内+线缆 "
       f"{R_TOTAL_OHM * 1000:.0f}mΩ）。**首板示波器实测义务。**",
       f"- 开机+浪涌保守叠加 {BOOT_COMBINED_MA:.0f}mA → VIN(min) {BOOT_COMBINED_VIN}V"
       f"（裕量 {BOOT_COMBINED_MARGIN}mV）；适配器瞬态响应未计，不能写成已通过。",
       "- 不能用 11µF 输入电容按 ΔV=I·t/C 单独承担（会得到 178V）；470µF 在开关输出侧，"
       "充电电荷来自适配器。", "",
       "## 明确不支持/仅限条件", ""]
for u in UNSUPPORTED_COMBOS:
    md.append(f"- **{u['name']}** = {u['rail_5v_ma']}mA：{u['reason']}")
md += ["- 全白（2276mA）在 45mΩ 线缆下 VIN="
       f"{FULL_WHITE['vchain']['vin_min_v']}V < 4.5V；即使功放静音的全白（"
       f"{rows['full_white_audio_off']['rail_5v_ma']:.0f}mA）也只有 "
       f"{rows['full_white_audio_off']['vchain']['vin_min_v']}V——全白不是 4.75V 最低线下的可工作点。",
       "- 正常产品点应是：60% 亮度 + 1W 功放 + 扩展关；WiFi TX 与音频/全白由固件串行化。", "",
       "## 设计裕量（LIMIT/HOLD）", ""]
for c in limits:
    md.append(f"- **{c['result']}** — {c['check']}：{c['detail']}")
md += ["", "## 模型一致性检查", ""]
for c in checks:
    md.append(f"- **{c['result']}** — {c['check']}：{c['detail']}")
md += ["", "## 未证义务", ""]
for o in out["obligations"]:
    md.append(f"- {o}")
(base / "budget.md").write_text("\n".join(md) + "\n", encoding="utf-8")

fails = [c for c in checks if c["result"] == "FAIL"]
limit_n = len([c for c in limits if c["result"] == "LIMIT"])
hold_n = len([c for c in limits if c["result"] == "HOLD"])
print(f"power_budget v2.1: {len(checks) - len(fails)}/{len(checks)} 模型检查 PASS；"
      f"{limit_n} LIMIT / {hold_n} HOLD；常规最坏 {REGULAR_WORST:.0f}mA；"
      f"全白 {FULL_WHITE['rail_5v_ma']:.0f}mA；浪涌 {inrush_a * 1000:.0f}mA")
for c in fails:
    print("  FAIL", c["check"], "—", c["detail"])
for c in limits:
    if c["result"] != "PASS":
        print(" ", c["result"], c["check"], "—", c["detail"])
raise SystemExit(1 if fails else 0)
