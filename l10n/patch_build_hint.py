"""恢复作者原有的“构建成功即给出安装命令”自定义提示（26.3.dev0 版曾手工加入，升级 26.3.1 时需重新注入）。"""
import pathlib

p = pathlib.Path("src/pip/_internal/wheel_builder.py")
s = p.read_text(encoding="utf-8")

OLD = '''                os.replace(wheel_path, dest_path)
                logger.info(
                    "已为 %s 创建 wheel：filename=%s size=%d sha256=%s",
                    req.name,
                    wheel_name,
                    length,
                    wheel_hash.hexdigest(),
                )'''

NEW = '''                os.replace(wheel_path, dest_path)
                final_path = os.path.abspath(dest_path)
                logger.info(
                    "已为 %s 构建轮子：文件名：%s 大小：%d sha256：%s，安装方式：\\n"
                    "#bash\\n"
                    "pip install --force-reinstall %s\\n"
                    "\\n"
                    "或者：#bash\\n"
                    'find -name "*.whl" -exec pip install --force-reinstall {} \\\\;',
                    req.name,
                    wheel_name,
                    length,
                    wheel_hash.hexdigest(),
                    final_path,
                )'''

assert s.count(OLD) == 1, s.count(OLD)
p.write_text(s.replace(OLD, NEW), encoding="utf-8")
print("build hint restored")
