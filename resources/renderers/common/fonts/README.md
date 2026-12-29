# Bot 图片卡片共享字体

`bot/renderers/kit.py` 只加载随项目部署的字体，不使用 Windows/Linux 的系统字体兜底。主字体在 `resources/font/`；本目录放跨卡片共用、不随主字体发布的补字字体。

## 回退顺序

1. HarmonyOS Sans SC 主字体（`resources/font/`，按卡片请求的 black/bold/medium 字重）。
2. emoji 仍走 `NotoEmoji-Variable.ttf`，保持单色轮廓与现有配色。
3. 非 emoji 缺字依次尝试 `FreeSerif.ttf` → `NotoSansCanadianAboriginal-VF.ttf`。
4. 都没有字形时才使用占位符。

不可见控制符（Cf/Cc/Cs/Cn、零宽空格、双向控制符）与 Hangul Filler 等不进入补字链，由 `kit.text_runs()` 直接跳过。若昵称不含任何可见字符，业务层按无昵称回退 QQ/UID。

## NotoEmoji-Variable.ttf

- 用途：emoji 字形。
- 来源：<https://github.com/google/fonts/tree/main/ofl/notoemoji>
- 许可：SIL Open Font License 1.1，见同目录 `OFL.txt`
- SHA-256：`DE6C18832938AFC99CAF132B39D6A30A19BAC7F2E812E28DB2535B4608D27551`

## FreeSerif.ttf

- 用途：数学字母及主字体缺失的通用数学/符号字符（含组合包围符）。
- 来源：GNU FreeFont `freefont-ttf-20120503.zip`，<https://ftp.gnu.org/gnu/freefont/>
- 许可：GPLv3+ 及字体嵌入例外；见同目录 `FreeSerif-COPYING.txt` 与 `FreeSerif-README.txt`
- SHA-256：`658563C732EAFDC851DE2B3F38B27D0AFCDE5674B2F93440971B9693438C6494`

## NotoSansCanadianAboriginal-VF.ttf

- 用途：加拿大原住民音节文字（例如 `ᗜ` / U+15DC）的回退。
- 来源：<https://github.com/google/fonts/tree/main/ofl/notosanscanadianaboriginal>
- 许可：SIL Open Font License 1.1，见同目录 `OFL-NotoSansCanadianAboriginal.txt`
- SHA-256：`81B0F7E7CA48B28E343BB6A523A066743ACEDFBB29F374CBE4501E6D5F08F7AF`
