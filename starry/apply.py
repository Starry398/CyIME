#!/usr/bin/env python3
"""Starry 补丁：新增「柔和蓝 · 莫奈深色」主题（浅色柔和蓝，深色取莫奈取色的深色）。

不改上游文件结构，只在 CI 工作区里做精确文本插入；apply 失败即退出非 0。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
KT = ROOT / "app/src/main/java/com/kingzcheung/xime/ui/theme/KeyboardTheme.kt"
VM = ROOT / "app/src/main/java/com/kingzcheung/xime/viewmodel/ThemeSettingsViewModel.kt"
NEW_ID = "soft_blue_monet_dark"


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
    "        val loaded = attachSoftBlueDynamicDark(withDynamicTheme(context, overridden + newThemes))",
    "reload-loaded",
)

# 2) refreshDynamicSchemes(): 换壁纸后同步重算混合主题的深色
kt = replace_once(
    kt,
    "            themesCache = withImage\n            themesMapCache = withImage.associateBy { it.id }",
    "            val blended = attachSoftBlueDynamicDark(withImage)\n"
    "            themesCache = blended\n"
    "            themesMapCache = blended.associateBy { it.id }",
    "refresh-cache",
)

# 3) 新增合成主题 + 挂载函数（插在 themes getter 之前）
ANCHOR = (
    "    /** 预计算后的主题列表（组合中读取会订阅缓存重建）。 */\n"
    "    val themes: List<KeyboardColorScheme>\n"
    "        get() = themesCache"
)
ADDITION = '''    /** 「柔和蓝 · 莫奈深色」：浅色沿用柔和蓝，深色取当前莫奈取色的深色。 */
    internal object SoftBlueDynamicDark {
        const val ID = "soft_blue_monet_dark"
        const val NAME = "柔和蓝 · 莫奈深色"

        fun build(dynamic: KeyboardColorScheme) =
            SoftBlueTheme.create(ID, NAME).copy(
                specialKeyDark = dynamic.specialKeyDark,
                enterKeyDark = dynamic.enterKeyDark ?: dynamic.specialKeyDark,
                specialKeyTextColorDark = dynamic.specialKeyTextColorDark,
                accentDark = dynamic.accentDark,
                primaryDark = dynamic.primaryDark,
                primaryContainerDark = dynamic.primaryContainerDark,
                surfaceDark = dynamic.surfaceDark,
                keyboardBgDark = dynamic.keyboardBgDark,
                keyBgDark = dynamic.keyBgDark,
                candidateBarBgDark = dynamic.candidateBarBgDark,
                keyTextColorDark = dynamic.keyTextColorDark,
                candidateTextColorDark = dynamic.candidateTextColorDark,
                candidateSelectedTextColorDark = dynamic.candidateSelectedTextColorDark,
                dividerColorDark = dynamic.dividerColorDark,
                keyboardBackground = dynamic.keyboardBackground,
                keyBackground = dynamic.keyBackground,
                candidateBarBackground = dynamic.candidateBarBackground,
            )
    }

    /** 把混合主题排在柔和蓝后面；没有莫奈（Android 12 以下）时原样返回。 */
    private fun attachSoftBlueDynamicDark(themes: List<KeyboardColorScheme>): List<KeyboardColorScheme> {
        val dynamic = themes.firstOrNull { it.isDynamic } ?: return themes
        val blend = SoftBlueDynamicDark.build(dynamic)
        val at = themes.indexOfFirst { it.id == SoftBlueTheme.ID }.let { if (it < 0) themes.size else it + 1 }
        return themes.filterNot { it.id == blend.id }.toMutableList().also { it.add(at, blend) }
    }

    /** 预计算后的主题列表（组合中读取会订阅缓存重建）。 */
    val themes: List<KeyboardColorScheme>
        get() = themesCache'''
kt = replace_once(kt, ANCHOR, ADDITION, "object-insert")
KT.write_text(kt, encoding="utf-8")

# 4) 设置页主题列表放行新主题
vm = VM.read_text(encoding="utf-8")
vm = replace_once(
    vm,
    "    com.kingzcheung.xime.ui.theme.SoftBlueTheme.ID,\n"
    ") + com.kingzcheung.xime.ui.theme.TonalThemes.create().map { it.id } +",
    "    com.kingzcheung.xime.ui.theme.SoftBlueTheme.ID,\n"
    "    \"soft_blue_monet_dark\",\n"
    ") + com.kingzcheung.xime.ui.theme.TonalThemes.create().map { it.id } +",
    "offered-themes",
)
VM.write_text(vm, encoding="utf-8")

print(f"[OK] patched: {KT.name}, {VM.name}")
