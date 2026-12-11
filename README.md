# PyPi-Chinese-For-Termux

pip 26.3.1 简体中文版（Termux / 全平台通用）。仓库同时就是 pip 源码树：`src/pip/` 是汉化后的源码，根目录的 wheel 与 zip 是打包产物。

翻译范围：面向用户的提示、报错、帮助文本、命令摘要与 docstring。`pip`、`PyPI`、`wheel`、`sdist`、`VCS`、`PEP xxx`、`setuptools`、`site-packages` 等专有名词、命令名、选项名、`%s` 占位符一律原样保留；`_vendor` 与 shell 补全脚本不译。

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

## 目录说明

- `src/pip/`：汉化后的 pip 源码树
- `pip-26.3.1-py3-none-any.whl`：汉化后的可安装 wheel
- `pip-zh.zip`：汉化源码包（`src/` + 构建文件）
- `pip-src/`、`pip-orig.zip`：上游 26.3.1 原始源码快照，便于对照
- `pip_extracted/`：wheel 解包结果
- `legacy/`：早期 26.3.dev0 版本产物，仅作存档
