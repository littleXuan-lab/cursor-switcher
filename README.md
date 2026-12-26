# 一键更换鼠标样式 · Cursor Switcher

轻量、即开即用的 Windows 鼠标光标样式一键切换工具，开箱内置 **23 套完整鼠标主题**（14 套高星开源精选 + 6 套原创高清主题 + 3 套系统自带）。直接调用 Win32 `SystemParametersInfoW` 实时刷新系统指针，**点击即可秒换，无需重启资源管理器或注销**。

![界面预览](./assets/preview.png)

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

## 主要特性

- **一键秒换 & 实时预览**：支持按「全部 / 开源精选 / 内置原创 / 系统自带 / 本地导入」分类筛选；单击卡片查看全套 15 种光标样式，点击「一键应用」或双击卡片立即生效，右侧内置悬停手感测试区。
- **支持导入第三方光标包**：支持解析 `.inf` 光标安装文件，或直接选择包含 `.cur` / `.ani` 文件的文件夹（自动按中英文常见命名匹配 15 种角色），并独立复制到程序 `themes/` 目录保存。
- **指针尺寸快速切换**：顶部一键切换 `标准 (32px)` / `中号 (48px)` / `大号 (64px)`。
- **自动备份 & 一键还原**：首次运行自动备份用户原始鼠标配置到 `backup/original_cursors.json`，随时可一键恢复 Windows 默认或还原初始备份。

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
