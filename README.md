# 一键更换鼠标样式 & 顾晴雪桌宠 · Cursor Switcher

轻量、即开即用的 Windows 桌面美化二合一工具：
- **🖱 一键换标**：开箱内置 **23 套完整鼠标主题**（14 套高星开源精选 + 6 套原创高清主题 + 3 套系统自带），直接调用 Win32 `SystemParametersInfoW` **实时生效，无需重启资源管理器或注销**。
- **🐾 内置顾晴雪独立桌宠**：完整内置 60FPS Live2D 2.5D 桌宠，支持 Bongo-Cat 实时键鼠敲击同步、7 套换装、5 套手绘桌台皮肤、全身自由巡逻双形态，以及 **「鼠标样式 + 服装 + 桌台」一键套装联动**！

![鼠标样式界面预览](./assets/preview.png)

## 内置顾晴雪桌宠 & 一键套装联动

![顾晴雪桌宠控制台](./assets/pet_console.png)

- **一键启停与遥控**：内置 Win32 `WM_COMMAND` 实时控制通道，点击即可切换服装、桌台皮肤、缩放比例（75%–150%）、互动动作与行为开关。
- **6 套一键联动套装**：点击即可同时切换匹配的 Windows 鼠标样式 + 顾晴雪服装 + 手绘桌台皮肤（极夜赛博、樱花甜粉、冰晶初雪、森系抹茶、暗夜黑金女仆、冬日暖咖）。

## 内置 14 套开源精选鼠标包

全部已完整内置 15 种 Windows 光标角色（含 `.ani` 动态加载动画），开箱即用：

![开源精选鼠标包](./assets/oss_themes.png)

- **现代极简 / 系统风**：`Bibata 经典黑` · `Bibata 冰晶白` · `Bibata 琥珀橙` · `macOS 经典黑` · `macOS 纯净白` · `macOS 阴影 4K` · `Posy 几何白` · `Posy 几何黑` · `Win11 暗夜极简`
- **二次元 / 像素萌系**：`芙莉莲 · Frieren` · `芙宁娜 · Furina` · `阿尼亚 · Anya` · `千早爱音 · Anon` · `艾莲 · Ellen Joe`

> 各开源鼠标包的原项目出处与许可证详见 [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md)。

## 内置 6 套原创高清主题

![内置原创光标主题](./assets/themes.png)

- **原创主题**：`赛博霓虹` · `樱花奶霜` · `暗夜黑金` · `冰蓝星辰` · `复古像素` · `森系抹茶`
- **系统主题**：`Windows 默认` · `Windows 经典黑` · `Windows 反转色`

## 快速开始

### 环境要求

- Windows 10 / 11
- Python 3.9+

### 安装依赖

```powershell
pip install -r requirements.txt
```

### 运行方式

双击项目目录下的任意启动文件（无黑框）：
- `一键更换鼠标样式.bat`（推荐）
- `一键更换鼠标样式.pyw`

或命令行运行：

```powershell
python app.py
```

## License

本项目自身源码采用 [MIT](./LICENSE) 协议开源；内置的第三方开源鼠标包遵循其各自原项目许可证，详见 [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md)。
