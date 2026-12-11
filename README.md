# PyPi-Chinese-For-Termux

pip 26.3.1 简体中文版（Termux / 全平台通用）。仓库同时就是 pip 源码树：`src/pip/` 是汉化后的源码，根目录的 wheel 与 zip 是打包产物。

翻译范围：面向用户的提示、报错、帮助文本、命令摘要与 docstring。`pip`、`PyPI`、`wheel`、`sdist`、`VCS`、`PEP xxx`、`setuptools`、`site-packages` 等专有名词、命令名、选项名、`%s` 占位符一律原样保留；`shell` 补全脚本不译；`_vendor` 内第三方库只汉化其日志文案（`pip -v` 时会打印出来的部分），代码与接口保持原样。

## 安装

方式一：直接安装 wheel（推荐）

```bash
pip install --force-reinstall ./pip-26.3.1-py3-none-any.whl
```

方式二：解压覆盖到 site-packages（pip 自身不可用时）

```bash
unzip -o ./pip-26.3.1-py3-none-any.whl -d $(python -c "import site; print(site.getsitepackages()[0])")
```

方式三：从源码 zip 安装

```bash
unzip -o pip-zh.zip && cd pip-zh && pip install --no-build-isolation .
```

Termux 上还没有 pip 的话，先 `pkg install python`，再 `python -m ensurepip --upgrade`。

## 验证

```bash
python -m pip --version
python -m pip --help
python -m pip install --help
```

## 回滚为官方英文版

```bash
pip install --force-reinstall pip==26.3.1
```

## 构建成功后的安装提示

`pip wheel` 或 `pip install` 触发本地构建、wheel 构建成功时，终端会直接打印可粘贴的安装命令（沿用作者早期在源码里加的自定义日志）：

```text
已为 six 构建轮子：文件名：six-1.17.0-py2.py3-none-any.whl 大小：11132 sha256：...，安装方式：
#bash
pip install --force-reinstall /path/to/six-1.17.0-py2.py3-none-any.whl
```

`pip wheel -w 目录` 场景下，wheel 复制到目标目录后还会补一条带绝对路径的安装命令。

## 目录说明

- `src/pip/`：汉化后的 pip 源码树
- `pip-26.3.1-py3-none-any.whl`：汉化后的可安装 wheel
- `pip-zh.zip`：汉化源码包（`src/` + 构建文件）
- `pip-src/`、`pip-orig.zip`：上游 26.3.1 原始源码快照，便于对照
- `pip_extracted/`：wheel 解包结果
- `legacy/`：早期 26.3.dev0 版本产物，仅作存档
