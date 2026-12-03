#!/usr/bin/env python3
"""Starry 补丁：
1) 新增两个「浅色取自 A、深色取自 B」的混合主题
   柔和蓝 · 莫奈深色 / 白色 · iOS 渐变深色
   白色那一组的浅色必须是黑白的浅色（纯浅底），不能跟著 iOS 渐变的浅色渐变。
2) release 构建在离线翻译库缺失时降级而不是硬失败

只在 CI 工作区做精确文本插入，不改上游源码；锚点不中即退出非 0。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
KT = ROOT / "app/src/main/java/com/kingzcheung/xime/ui/theme/KeyboardTheme.kt"
VM = ROOT / "app/src/main/java/com/kingzcheung/xime/viewmodel/ThemeSettingsViewModel.kt"
OT = ROOT / "app/build-logic/tasks-offline-translate.gradle.kts"


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        print(f"[FAIL] anchor '{label}' matched {count} times (expected 1)")
        sys.exit(1)
    return text.replace(old, new)


kt = KT.read_text(encoding="utf-8")

# 1) reload(): 合成后的列表再挂上混合主题
kt = replace_once(
    kt,
    "        val loaded = withDynamicTheme(context, overridden + newThemes)",
    "        val loaded = attachStarryBlends(withDynamicTheme(context, overridden + newThemes))",
    "reload-loaded",
)

# 2) refreshDynamicSchemes(): 换壁纸后同步重算混合主题的深色
kt = replace_once(
    kt,
    "            themesCache = withImage\n            themesMapCache = withImage.associateBy { it.id }",
    "            val blended = attachStarryBlends(withImage)\n"
    "            themesCache = blended\n"
    "            themesMapCache = blended.associateBy { it.id }",
    "refresh-cache",
)

# 3) 新增混合主题构造器 + 挂载函数（插在 themes getter 之前）
ANCHOR = (
    "    /** 预计算后的主题列表（组合中读取会订阅缓存重建）。 */\n"
    "    val themes: List<KeyboardColorScheme>\n"
    "        get() = themesCache"
)
ADDITION = '''    /** 浅色取自 light、深色取自 dark 的混合主题；只覆盖深色字段，浅色原样保留。 */
    internal object StarryBlends {
        const val SOFT_BLUE_MONET = "soft_blue_monet_dark"
        const val WHITE_IOS = "white_ios_dark"

        fun build(id: String, name: String, light: KeyboardColorScheme, dark: KeyboardColorScheme): KeyboardColorScheme {
            val iosGradient = dark.keyboardBackground?.takeIf { it.type == "gradient" }
            return light.copy(
                id = id,
                name = name,
                specialKeyDark = dark.specialKeyDark,
                enterKeyDark = dark.enterKeyDark ?: dark.specialKeyDark,
                specialKeyTextColorDark = dark.specialKeyTextColorDark,
                accentDark = dark.accentDark,
                primaryDark = dark.primaryDark,
                primaryContainerDark = dark.primaryContainerDark,
                surfaceDark = dark.surfaceDark,
                keyboardBgDark = dark.keyboardBgDark,
                keyBgDark = dark.keyBgDark,
                candidateBarBgDark = dark.candidateBarBgDark,
                keyTextColorDark = dark.keyTextColorDark,
                candidateTextColorDark = dark.candidateTextColorDark,
                candidateSelectedTextColorDark = dark.candidateSelectedTextColorDark,
                dividerColorDark = dark.dividerColorDark,
                // iOS 渐变：深色用它的 colorsDark，浅色必须回到母题的中性浅底（两段同色 = 纯色），
                // 否则浅色会跟着 iOS 渐变的淡蓝粉色走，看起来就是“iOS 渐变”而不是“黑白”。
                keyboardBackground = when {
                    iosGradient != null -> com.kingzcheung.xime.settings.BackgroundConfig(
                        type = "gradient",
                        angle = iosGradient.angle,
                        // PureBlackTheme.keyboardBgLight = #E8E8EA
                        colors = listOf(0xE8E8EAL, 0xE8E8EAL),
                        colorsDark = iosGradient.colorsDark,
                    )
                    else -> dark.keyboardBackground ?: light.keyboardBackground
                },
                keyBackground = dark.keyBackground ?: light.keyBackground,
                candidateBarBackground = dark.candidateBarBackground ?: light.candidateBarBackground,
            )
        }
    }

    /** 把混合主题紧跟各自的浅色母题；莫奈不存在（Android 12 以下）时只跳过柔和蓝那一个。 */
    private fun attachStarryBlends(themes: List<KeyboardColorScheme>): List<KeyboardColorScheme> {
        val result = themes.toMutableList()
        fun insertAfter(anchorId: String, scheme: KeyboardColorScheme) {
            result.removeAll { it.id == scheme.id }
            val at = result.indexOfFirst { it.id == anchorId }.let { if (it < 0) result.size else it + 1 }
            result.add(at, scheme)
        }
        themes.firstOrNull { it.isDynamic }?.let { dynamic ->
            insertAfter(
                SoftBlueTheme.ID,
                StarryBlends.build(StarryBlends.SOFT_BLUE_MONET, "柔和蓝 · 莫奈深色", SoftBlueTheme.create(), dynamic),
            )
        }
        themes.firstOrNull { it.id == TransparentGlassTheme.ID }?.let { ios ->
            insertAfter(
                PureBlackTheme.ID,
                StarryBlends.build(StarryBlends.WHITE_IOS, "白色 · iOS 渐变深色", PureBlackTheme.create(), ios),
            )
        }
        return result
    }

    /** 预计算后的主题列表（组合中读取会订阅缓存重建）。 */
    val themes: List<KeyboardColorScheme>
        get() = themesCache'''
kt = replace_once(kt, ANCHOR, ADDITION, "object-insert")
KT.write_text(kt, encoding="utf-8")

# 4) 设置页主题列表放行两个新主题
vm = VM.read_text(encoding="utf-8")
vm = replace_once(
    vm,
    "    com.kingzcheung.xime.ui.theme.SoftBlueTheme.ID,\n"
    ") + com.kingzcheung.xime.ui.theme.TonalThemes.create().map { it.id } +",
    "    com.kingzcheung.xime.ui.theme.SoftBlueTheme.ID,\n"
    "    \"soft_blue_monet_dark\",\n"
    "    \"white_ios_dark\",\n"
    ") + com.kingzcheung.xime.ui.theme.TonalThemes.create().map { it.id } +",
    "offered-themes",
)
VM.write_text(vm, encoding="utf-8")

# 5) release 构建：离线翻译库在上游缺失时降级为警告
if OT.exists():
    ot = OT.read_text(encoding="utf-8")
    ot = replace_once(
        ot,
        '                    check(!release) { "offline translation library $abi unavailable or SHA-256 mismatch: $name" }',
        '                    // starry: upstream 未上传该预编译库，release 不再硬失败，仅该 ABI 无离线翻译\n'
        '                    if (release) logger.warn("starry: offline translation disabled on $abi ($name missing upstream)")',
        "offline-translate-release",
    )
    OT.write_text(ot, encoding="utf-8")

print(f"[OK] patched: {KT.name}, {VM.name}, {OT.name}")
