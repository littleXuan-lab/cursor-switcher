# 一键更换鼠标样式 · Cursor Switcher

轻量、即开即用的 Windows 鼠标光标样式一键切换工具。直接调用 Win32 `SystemParametersInfoW` 实时刷新系统指针，**点击即可秒换，无需重启资源管理器或注销**。

![界面预览](./assets/preview.png)

## 内置 6 套原创高清主题

每套原创主题均包含完整 **15 种 Windows 光标角色**（正常选择、链接手型、加载中、文本输入、不可用、缩放箭头等），内置 `32×32` / `48×48` 双分辨率与精确热点坐标：

![内置原创光标主题](./assets/themes.png)

- **原创主题**：`赛博霓虹` · `樱花奶霜` · `暗夜黑金` · `冰蓝星辰` · `复古像素` · `森系抹茶`
- **系统主题**：`Windows 默认` · `Windows 经典黑` · `Windows 反转色`

## 主要特性

- **一键秒换 & 实时预览**：单击卡片查看全套 15 种光标样式，点击「一键应用」或双击卡片立即生效，右侧内置悬停手感测试区。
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

> 如需重新生成内置 6 套原创光标文件，可运行 `python theme_generator.py`。

## 项目结构

```text
cursor-switcher/
├── app.py                     # 高 DPI 桌面 GUI 主程序
├── cursor_engine.py           # Windows 注册表读写、Win32 刷新、.cur/.ani/.inf 解析引擎
├── theme_generator.py         # 内置 6 套原创高清光标生成器
├── 一键更换鼠标样式.bat         # Windows 双击无黑框启动脚本
├── 一键更换鼠标样式.pyw         # Pythonw 无黑框入口
├── themes/                    # 内置原创主题与本地导入主题存放目录
├── assets/                    # README 预览截图
└── requirements.txt           # 依赖清单
```

## License

[MIT](./LICENSE)
