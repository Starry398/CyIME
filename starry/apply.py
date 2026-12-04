#!/usr/bin/env python3
"""Starry 补丁：
1) 新增一个「浅色取自柔和蓝、深色取自莫奈」的混合主题：柔和蓝 · 莫奈深色
   （白色 · iOS 深色已于 2026-12-03 按用户要求移除：它与 iOS 渐变原版重合）
2) release 构建在离线翻译库缺失时降级而不是硬失败
3) 自用 fork：签名校验一律视为 SKIPPED（设置页弹窗和底部提示条都不出现）
4) 安装身份加 .starry 后缀（与官方版共存），检查更新指向本仓库 Release

只在 CI 工作区做精确文本插入，不改上游源码。
每个锚点允许多个候选写法（任一命中即可）；全部不中才退出非 0。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
KT = ROOT / "app/src/main/java/com/kingzcheung/xime/ui/theme/KeyboardTheme.kt"
VM = ROOT / "app/src/main/java/com/kingzcheung/xime/viewmodel/ThemeSettingsViewModel.kt"
OT = ROOT / "app/build-logic/tasks-offline-translate.gradle.kts"
IG = ROOT / "app/src/main/java/com/kingzcheung/xime/security/InstallIntegrity.kt"
BD = ROOT / "app/build.gradle.kts"
AU = ROOT / "app/src/main/java/com/kingzcheung/xime/update/AppUpdateCatalog.kt"


def replace_first(text: str, pairs, label: str) -> str:
    """pairs = [(old, new), ...]；命中一次就替换，多个候选容错。"""
    counts = []
    for index, (old, new) in enumerate(pairs):
        count = text.count(old)
        counts.append(count)
        if count == 1:
            if index > 0:
                print(f"[INFO] anchor '{label}' matched variant #{index + 1}")
            return text.replace(old, new)
    print(f"[FAIL] anchor '{label}': no candidate matched exactly once, counts={counts}")
    sys.exit(1)


kt = KT.read_text(encoding="utf-8")

# 1) reload(): 合成后的列表再挂上混合主题
kt = replace_first(
    kt,
    [
        (
            "        val loaded = withDynamicTheme(context, overridden + newThemes)",
            "        val loaded = attachStarryBlends(withDynamicTheme(context, overridden + newThemes))",
        ),
        (
            "        val loaded = withDynamicTheme(context, overridden)",
            "        val loaded = attachStarryBlends(withDynamicTheme(context, overridden))",
        ),
        (
            "val loaded = withDynamicTheme(context, overridden + newThemes)",
            "val loaded = attachStarryBlends(withDynamicTheme(context, overridden + newThemes))",
        ),
    ],
    "reload-loaded",
)

# 2) refreshDynamicSchemes(): 换壁纸后同步重算混合主题的深色
kt = replace_first(
    kt,
    [
        (
            "            themesCache = withImage\n            themesMapCache = withImage.associateBy { it.id }",
            "            val blended = attachStarryBlends(withImage)\n"
            "            themesCache = blended\n"
            "            themesMapCache = blended.associateBy { it.id }",
        ),
        (
            "        themesCache = withImage\n        themesMapCache = withImage.associateBy { it.id }",
            "        val blended = attachStarryBlends(withImage)\n"
            "        themesCache = blended\n"
            "        themesMapCache = blended.associateBy { it.id }",
        ),
    ],
    "refresh-cache",
)

# 3) 新增混合主题构造器 + 挂载函数（插在 themes getter 之前；锚点不包含 KDoc 注释行）
ADDITION = '''    /** 浅色取自 light、深色取自 dark 的混合主题。渐变背景压成平均纯色。 */
    internal object StarryBlends {
        const val SOFT_BLUE_MONET = "soft_blue_monet_dark"

        /** 渐变背景取各色平均值，变一个纯色；非渐变主题直接用自己的深色底。 */
        private fun flatBackground(dark: KeyboardColorScheme): Color {
            val config = dark.keyboardBackground
            if (config?.type != "gradient") return dark.keyboardBgDark
            val stops = (config.colorsDark ?: config.colors)?.takeIf { it.isNotEmpty() }
                ?: return dark.keyboardBgDark
            var r = 0L
            var g = 0L
            var b = 0L
            for (value in stops) {
                r += (value shr 16) and 0xFF
                g += (value shr 8) and 0xFF
                b += value and 0xFF
            }
            val n = stops.size.toLong()
            return Color(0xFF000000 or ((r / n) shl 16) or ((g / n) shl 8) or (b / n))
        }

        fun build(id: String, name: String, light: KeyboardColorScheme, dark: KeyboardColorScheme): KeyboardColorScheme {
            val flat = flatBackground(dark)
            return light.copy(
                id = id,
                name = name,
                specialKeyDark = dark.specialKeyDark,
                enterKeyDark = dark.enterKeyDark ?: dark.specialKeyDark,
                specialKeyTextColorDark = dark.specialKeyTextColorDark,
                accentDark = dark.accentDark,
                primaryDark = dark.primaryDark,
                primaryContainerDark = dark.primaryContainerDark,
                surfaceDark = flat,
                keyboardBgDark = flat,
                keyBgDark = dark.keyBgDark,
                candidateBarBgDark = flat,
                keyTextColorDark = dark.keyTextColorDark,
                candidateTextColorDark = dark.candidateTextColorDark,
                candidateSelectedTextColorDark = dark.candidateSelectedTextColorDark,
                dividerColorDark = dark.dividerColorDark,
                // 不把来源主题的渐变/图片直接铺上去：底色用 flatBackground 的平均色。
                keyboardBackground = null,
                keyBackground = null,
                candidateBarBackground = null,
            )
        }
    }

    /** 把混合主题跟在各自的浅色母题后；莫奈不存在（Android 12 以下）时整个跳过。 */
    private fun attachStarryBlends(themes: List<KeyboardColorScheme>): List<KeyboardColorScheme> {
        val dynamic = themes.firstOrNull { it.isDynamic } ?: return themes
        val result = themes.toMutableList()
        result.removeAll { it.id == StarryBlends.SOFT_BLUE_MONET }
        val at = result.indexOfFirst { it.id == SoftBlueTheme.ID }.let { if (it < 0) result.size else it + 1 }
        result.add(
            at,
            StarryBlends.build(StarryBlends.SOFT_BLUE_MONET, "柔和蓝 · 莫奈深色", SoftBlueTheme.create(), dynamic),
        )
        return result
    }

    /** 预计算后的主题列表（组合中读取会订阅缓存重建）。 */
    val themes: List<KeyboardColorScheme>
        get() = themesCache'''
kt = replace_first(
    kt,
    [
        (
            "    val themes: List<KeyboardColorScheme>\n        get() = themesCache",
            ADDITION,
        ),
        (
            "val themes: List<KeyboardColorScheme>\n        get() = themesCache",
            ADDITION.replace("\n    ", "\n        "),
        ),
    ],
    "object-insert",
)
KT.write_text(kt, encoding="utf-8")

# 4) 设置页主题列表放行新主题
vm = VM.read_text(encoding="utf-8")
vm = replace_first(
    vm,
    [
        (
            "    com.kingzcheung.xime.ui.theme.SoftBlueTheme.ID,\n"
            ") + com.kingzcheung.xime.ui.theme.TonalThemes.create().map { it.id } +",
            "    com.kingzcheung.xime.ui.theme.SoftBlueTheme.ID,\n"
            "    \"soft_blue_monet_dark\",\n"
            ") + com.kingzcheung.xime.ui.theme.TonalThemes.create().map { it.id } +",
        ),
        (
            "SoftBlueTheme.ID,\n) + com.kingzcheung.xime.ui.theme.TonalThemes.create().map { it.id } +",
            "SoftBlueTheme.ID,\n    \"soft_blue_monet_dark\",\n"
            ") + com.kingzcheung.xime.ui.theme.TonalThemes.create().map { it.id } +",
        ),
    ],
    "offered-themes",
)
VM.write_text(vm, encoding="utf-8")

# 5) release 构建：离线翻译库在上游缺失时降级为警告
if OT.exists():
    ot = OT.read_text(encoding="utf-8")
    ot = replace_first(
        ot,
        [
            (
                '                    check(!release) { "offline translation library $abi unavailable or SHA-256 mismatch: $name" }',
                '                    // starry: upstream 未上传该预编译库，release 不再硬失败，仅该 ABI 无离线翻译\n'
                '                    if (release) logger.warn("starry: offline translation disabled on $abi ($name missing upstream)")',
            ),
            (
                '                check(!release) { "offline translation library $abi unavailable or SHA-256 mismatch: $name" }',
                '                // starry: upstream 未上传该预编译库，release 不再硬失败\n'
                '                if (release) logger.warn("starry: offline translation disabled on $abi ($name missing upstream)")',
            ),
        ],
        "offline-translate-release",
    )

    # 5b) 允许接受「从上游 APK 里抠出来」的 so。
    #     上游 release APK 里的 .so 已被 AGP strip，字节和构建时原版不同，
    #     所以 hash 一定对不上：只在 hash 匹配失败时退而接受一个像 ELF 的本地文件。
    ot = replace_first(
        ot,
        [
            (
                'fun offlineTranslateDownload(url: String, target: File, what: String) {',
                'fun isElfLibrary(file: File): Boolean {\n'
                '    if (!file.isFile || file.length() < 200_000L) return false\n'
                '    return runCatching {\n'
                '        file.inputStream().use { input ->\n'
                '            val header = ByteArray(4)\n'
                '            input.read(header) == 4 &&\n'
                '                header[0] == 0x7f.toByte() && header[1] == 0x45.toByte() &&\n'
                '                header[2] == 0x4c.toByte() && header[3] == 0x46.toByte()\n'
                '        }\n'
                '    }.getOrDefault(false)\n'
                '}\n'
                '\n'
                'fun offlineTranslateDownload(url: String, target: File, what: String) {',
            ),
        ],
        "offline-translate-elf-helper",
    )
    ot = replace_first(
        ot,
        [
            (
                '            val local = localDirs.flatMap { listOf(File(it, "$abi/libcytranslate.so"), File(it, name)) }\n'
                '                .firstOrNull { it.isFile && offlineTranslateSha256(it) == hash }',
                '            // starry: 从上游 release APK 抠出的 .so 已被 AGP strip，SHA-256 与上游原版不同；\n'
                '            // hash 匹配失败时接受任意像 ELF 的本地文件（仅本 fork 自建包使用）。\n'
                '            val candidates = localDirs.flatMap { listOf(File(it, "$abi/libcytranslate.so"), File(it, name)) }\n'
                '                .filter { it.isFile }\n'
                '            val local = candidates.firstOrNull { offlineTranslateSha256(it) == hash }\n'
                '                ?: candidates.firstOrNull { isElfLibrary(it) }',
            ),
        ],
        "offline-translate-local-fallback",
    )
    OT.write_text(ot, encoding="utf-8")

# 6) 自用 fork：签名校验一律跳过（设置页弹窗与底部提示条都读这个结果）
ig = IG.read_text(encoding="utf-8")
ig = replace_first(
    ig,
    [
        (
            "        val result = if (BuildConfig.DEBUG) Result.SKIPPED else readSigners(context).let { signers ->\n"
            "            if (signers == null) Result.UNKNOWN else classify(signers.first, signers.second)\n"
            "        }",
            "        // starry: 自用 fork，签名不一致不再提示（弹窗与底部提示条都读这个结果）\n"
            "        if (!BuildConfig.DEBUG) runCatching { readSigners(context)?.let { classify(it.first, it.second) } }\n"
            "        val result = Result.SKIPPED",
        ),
    ],
    "integrity-skip",
)
IG.write_text(ig, encoding="utf-8")

# 7) 安装身份加 .starry 后缀：可与官方版共存；namespace 保持 com.kingzcheung.xime，源码不动
bd = BD.read_text(encoding="utf-8")
bd = replace_first(
    bd,
    [
        (
            '        applicationId = "com.cyletix.cyime"',
            '        // starry: 与官方版共存，安装身份加后缀；namespace 保持 com.kingzcheung.xime\n'
            '        applicationId = "com.cyletix.cyime.starry"',
        ),
    ],
    "application-id",
)
BD.write_text(bd, encoding="utf-8")

# 8) 检查更新指向本仓库：否则会下载上游官方包，装出来是第二个官方 CyIME
au = AU.read_text(encoding="utf-8")
OWNER_HITS = au.count("Cyletix/CyIME")
if OWNER_HITS != 3:
    print(f"[FAIL] anchor 'update-owner': expected 3 occurrences of Cyletix/CyIME, got {OWNER_HITS}")
    sys.exit(1)
au = au.replace("Cyletix/CyIME", "Starry398/CyIME")
# 魔搭副本是上游包，国内也直接读本仓库 Release
au = replace_first(
    au,
    [
        (
            'const val MODELSCOPE_RELEASES = DownloadMirrors.CYIME_MODELSCOPE + "app/releases.json"',
            'const val MODELSCOPE_RELEASES = RELEASES_API',
        ),
    ],
    "update-modelscope-releases",
)
au = replace_first(
    au,
    [
        (
            'const val MODELSCOPE_PAGE = "https://www.modelscope.cn/models/Cyletix/cyime-model/files"',
            'const val MODELSCOPE_PAGE = RELEASES_PAGE',
        ),
    ],
    "update-modelscope-page",
)
AU.write_text(au, encoding="utf-8")

print(f"[OK] patched: {KT.name}, {VM.name}, {OT.name}, {IG.name}, {BD.name}, {AU.name}")
