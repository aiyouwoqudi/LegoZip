import os
import sys
import tarfile
import math
import glob
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
from datetime import datetime
from pathlib import Path
import hashlib

# ================= 核心逻辑部分（优化版）=================
def calculate_md5_for_path(path, text_widget=None, log_func=None):
    """
    计算文件或文件夹的MD5总和。
    为了保证一致性，文件内容将按文件名排序后逐个读取计算。
    """
    def log(msg, level="info"):
        if log_func:
            log_func(msg, text_widget, level)
        else:
            print(f"[LOG] {msg}")

    hash_md5 = hashlib.md5()
    
    if os.path.isfile(path):
        log(f"🔍 计算单个文件 MD5: {os.path.basename(path)}")
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
    elif os.path.isdir(path):
        log(f"🔍 计算文件夹 MD5: {os.path.basename(path)}")
        # 获取所有文件列表并排序，以确保顺序一致
        all_files = []
        for root, dirs, files in os.walk(path):
            for file in sorted(files):
                full_path = os.path.join(root, file)
                all_files.append(full_path)
        
        # 按排序后的列表计算每个文件的MD5并累加
        for file_path in sorted(all_files):
            log(f"  -> 处理文件: {os.path.relpath(file_path, path)}", "info")
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_md5.update(chunk)
    else:
        raise FileNotFoundError(f"路径不存在: {path}")
    
    return hash_md5.hexdigest()


def log_message(msg, text_widget, level="info"):
    """带颜色日志"""
    def _update():
        timestamp = datetime.now().strftime("%H:%M:%S")
        text_widget.config(state='normal')
        
        # 设置颜色标签
        if level == "error":
            tag = "error"
            color = "#d32f2f"
        elif level == "success":
            tag = "success"
            color = "#388e3c"
        else:
            tag = "info"
            color = "#1976d2"
            
        # 创建标签如果不存在
        if tag not in text_widget.tag_names():
            text_widget.tag_configure(tag, foreground=color)
        
        text_widget.insert('end', f"[{timestamp}] ", tag)
        text_widget.insert('end', f"{msg}\n", tag)
        text_widget.see('end')
        text_widget.config(state='disabled')
    
    text_widget.after(0, _update)


def compress_and_split_logic(source_path, output_prefix, chunk_size_mb, calculate_md5, text_widget, progress_var, root):
    try:
        # --- 新增：根据选项决定是否计算源文件/文件夹的MD5 ---
        original_md5 = None
        if calculate_md5:
            log_message("🔒 开始计算源文件/文件夹的MD5...", text_widget)
            original_md5 = calculate_md5_for_path(source_path, text_widget, log_message)
            log_message(f"✅ 源文件MD5计算完成: {original_md5}", text_widget, "success")
        else:
            log_message("⏭️ 跳过MD5计算步骤", text_widget)
        # ----------------------------------------

        output_dir = os.path.dirname(output_prefix) or '.'
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir)
            
        base_name = os.path.basename(output_prefix)
        temp_archive_name = os.path.join(output_dir, f"{base_name}.tar.gz.part.tmp")
        
        log_message(f"📦 开始压缩：{os.path.basename(source_path)}", text_widget)
        root.update()
        
        with tarfile.open(temp_archive_name, "w:gz") as tar:
            arcname = os.path.basename(source_path).replace('\\', '/').replace('//', '/')
            tar.add(source_path, arcname=arcname)

        archive_size = os.path.getsize(temp_archive_name)
        log_message(f"✅ 压缩完成！原始大小: {archive_size / (1024*1024):.2f} MB", text_widget, "success")

        chunk_size_bytes = chunk_size_mb * 1024 * 1024
        total_chunks = math.ceil(archive_size / chunk_size_bytes) if archive_size > 0 else 1
        
        log_message(f"✂️  开始分卷：每卷 {chunk_size_mb} MB，共 {total_chunks} 卷", text_widget)
        root.update()

        with open(temp_archive_name, 'rb') as src_file:
            for i in range(total_chunks):
                chunk_filename = f"{output_prefix}.part.{i+1:03d}.tar.gz"
                with open(chunk_filename, 'wb') as chunk_file:
                    chunk_data = src_file.read(chunk_size_bytes)
                    if not chunk_data:
                        break
                    chunk_file.write(chunk_data)
                
                progress = int(((i + 1) / total_chunks) * 100)
                progress_var.set(progress)
                root.update()
                log_message(f"  → 已生成：{os.path.basename(chunk_filename)}", text_widget)

        os.remove(temp_archive_name)
        
        # --- 新增：根据选项决定是否将MD5值写入伴随文件 ---
        if calculate_md5 and original_md5:
            md5_file_path = f"{output_prefix}.md5"
            with open(md5_file_path, 'w', encoding='utf-8') as f:
                f.write(f"{original_md5}  {os.path.basename(temp_archive_name.replace('.part.tmp', ''))}\n")
            log_message(f"📝 MD5校验码已保存至: {os.path.basename(md5_file_path)}", text_widget, "success")
        else:
            log_message("⏭️ 跳过生成MD5校验文件", text_widget)
        # ------------------------------------

        progress_var.set(100)
        log_message("\n🎉 压缩分卷任务完成！", text_widget, "success")
        
        # 自动打开保存目录
        if messagebox.askyesno("完成", "是否打开保存目录？"):
            os.startfile(output_dir if output_dir != '.' else os.getcwd())
            
        messagebox.showinfo("成功", "文件压缩与分卷已完成！")

    except Exception as e:
        log_message(f"❌ 错误：{str(e)}", text_widget, "error")
        messagebox.showerror("错误", f"压缩过程中出错:\n{str(e)}")
        progress_var.set(0)


def merge_and_extract_logic(prefix_pattern, output_dir, text_widget, progress_var, root):
    try:
        if not os.path.isabs(prefix_pattern):
            search_pattern = os.path.join(os.getcwd(), f"{prefix_pattern}.part.*")
        else:
            search_pattern = f"{prefix_pattern}.part.*"
            
        part_files = glob.glob(search_pattern)

        if not part_files:
            raise FileNotFoundError(f"未找到任何匹配 '{prefix_pattern}.part.*' 的文件。\n请检查前缀路径是否正确。")

        def get_number(filename):
            match = re.search(r'part\.(\d+)', filename)
            return int(match.group(1)) if match else 0

        part_files.sort(key=get_number)
        
        # 检查连续性
        expected_numbers = list(range(1, len(part_files)+1))
        actual_numbers = [get_number(f) for f in part_files]
        if expected_numbers != actual_numbers:
            missing = set(expected_numbers) - set(actual_numbers)
            raise FileNotFoundError(f"分卷不连续！缺失编号：{sorted(missing)}")

        log_message(f"🔍 找到 {len(part_files)} 个分卷文件，开始合并...", text_widget)
        root.update()

        temp_merged_name = os.path.join(output_dir, "temp_merged.tar.gz")
        total_size = sum(os.path.getsize(f) for f in part_files)
        current_read = 0

        with open(temp_merged_name, 'wb') as outfile:
            for idx, part in enumerate(part_files):
                with open(part, 'rb') as infile:
                    while True:
                        chunk = infile.read(1024 * 1024)
                        if not chunk:
                            break
                        outfile.write(chunk)
                        current_read += len(chunk)
                        
                        if total_size > 0:
                            progress = int((current_read / total_size) * 100)
                            progress_var.set(progress)
                            if idx % 5 == 0: # 减少UI更新频率
                                root.update()

        log_message(f"✅ 分卷已合并为临时文件", text_widget)
        
        # --- 新增：计算合并后文件的MD5 (解压端始终计算，用于比对) ---
        log_message("🔒 计算合并后文件的MD5...", text_widget)
        merged_md5 = calculate_md5_for_path(temp_merged_name, text_widget, log_message)
        log_message(f"✅ 合并文件MD5计算完成: {merged_md5}", text_widget, "success")
        # -----------------------------------

        log_message("📥 正在解压...", text_widget)
        root.update()

        os.makedirs(output_dir, exist_ok=True)
        
        with tarfile.open(temp_merged_name, 'r:gz') as tar:
            try:
                tar.extractall(path=output_dir, filter='data')
            except TypeError:
                tar.extractall(path=output_dir)

        # --- 新增：尝试读取压缩时生成的MD5文件并进行比对 ---
        md5_file_path = f"{prefix_pattern}.md5"
        expected_md5 = None
        if os.path.exists(md5_file_path):
            try:
                with open(md5_file_path, 'r', encoding='utf-8') as f:
                    first_line = f.readline().strip()
                    expected_md5 = first_line.split()[0] if first_line else None
            except Exception as e:
                log_message(f"⚠️  读取MD5校验文件失败: {e}", text_widget, "error")
        
        if expected_md5:
            if merged_md5.lower() == expected_md5.lower():
                log_message(f"\n✅ MD5校验成功！数据完整无误。", text_widget, "success")
            else:
                log_message(f"\n❌ MD5校验失败！原始MD5: {expected_md5}, 当前MD5: {merged_md5}", text_widget, "error")
                messagebox.showwarning("警告", f"MD5校验失败！解压出的数据可能已损坏。\n原始MD5: {expected_md5}\n当前MD5: {merged_md5}")
        else:
            log_message(f"\n⚠️  未找到对应的MD5校验文件，无法自动验证数据完整性。", text_widget, "info")
        # ----------------------------------------------------

        os.remove(temp_merged_name) # 删除临时合并文件
        progress_var.set(100)
        log_message(f"\n✅ 解压完成！文件位于：{output_dir}", text_widget, "success")
        
        if messagebox.askyesno("完成", "是否打开解压目录？"):
            os.startfile(output_dir)
            
        messagebox.showinfo("成功", "分卷合并与解压已完成！")

    except Exception as e:
        log_message(f"❌ 错误：{str(e)}", text_widget, "error")
        messagebox.showerror("错误", f"解压过程中出错:\n{str(e)}")
        progress_var.set(0)


# ================= GUI 界面部分（含菜单栏）=================

class ModernBackupApp:
    def __init__(self, root):
        # --- 字体缩放因子 ---
        self.SCALE_FACTOR = 1.2
        # -------------------
        
        self.root = root
        self.root.title("📁 文件压缩分卷与合并解压工具 (2026版)")
        self.root.geometry("1000x750")
        self.root.minsize(900, 700)
        
        # 创建菜单栏
        self.create_menu()
        
        # 基础字体大小
        base_size = int(10 * self.SCALE_FACTOR)
        large_size = int(16 * self.SCALE_FACTOR)
        small_size = int(9 * self.SCALE_FACTOR)
        
        # 设置现代字体
        self.font_normal = ("Microsoft YaHei", base_size)
        self.font_bold = ("Microsoft YaHei", base_size, "bold")
        self.font_large = ("Microsoft YaHei", large_size, "bold")
        self.font_small = ("Microsoft YaHei", small_size)
        
        # 变量
        self.source_path = tk.StringVar()
        self.output_prefix = tk.StringVar()
        self.chunk_size = tk.IntVar(value=4000)
        self.calculate_md5 = tk.BooleanVar(value=True)  # 默认勾选
        self.merge_prefix = tk.StringVar()
        self.merge_output = tk.StringVar()
        
        self.create_widgets()

    def create_menu(self):
        """创建菜单栏"""
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        # 设置菜单字体（全局应用）
        menu_font = ("Microsoft YaHei", int(10 * self.SCALE_FACTOR))
        
        # 创建“关于”菜单
        about_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="关于(&A)", menu=about_menu, underline=0)

        # 设置菜单项字体
        about_menu.add_command(label="关于软件(&S)", command=self.show_about_software, underline=0)
        about_menu.add_command(label="关于作者(&A)", command=self.show_about_author, underline=0)

        # 全局设置菜单字体（适用于所有菜单项）
        self.root.option_add('*Menu.font', menu_font)

    def show_about_software(self):
        """显示关于软件的信息"""
        info = (
            "📁 文件压缩分卷与合并解压工具 (2026版)\n\n"
            "开发环境：python3.13.9\n"
            "开发工具：vscode 1.106.0 (user setup)\n"
            "当前版本：v1.0"
        )
        messagebox.showinfo("关于软件", info)

    def show_about_author(self):
        """显示关于作者的信息"""
        info = (
            "作者：XiaoMa\n"
            "联系邮箱：hello.xiaoma@hotmail.com"
        )
        messagebox.showinfo("关于作者", info)

    def create_widgets(self):
        # --- 字体缩放因子 ---
        self.SCALE_FACTOR = 1.2
        # -------------------

        # --- 创建菜单栏 ---
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        # 设置菜单字体（全局应用）
        menu_font = ("Microsoft YaHei", int(10 * self.SCALE_FACTOR))
        
        # 创建“关于”菜单
        about_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="关于(&A)", menu=about_menu, underline=0)

        # 添加子菜单项
        about_menu.add_command(label="关于软件(&S)", command=self.show_about_software, underline=0)
        about_menu.add_command(label="关于作者(&A)", command=self.show_about_author, underline=0)

        # 全局设置菜单字体（适用于所有菜单项）
        self.root.option_add('*Menu.font', menu_font)
        # -----------------

        # --- 设置全局样式 ---
        style = ttk.Style()
        style.theme_use('clam')

        # 定义字体大小
        base_size = int(10 * self.SCALE_FACTOR)
        large_size = int(16 * self.SCALE_FACTOR)
        small_size = int(9 * self.SCALE_FACTOR)

        # 设置通用字体
        self.font_normal = ("Microsoft YaHei", base_size)
        self.font_bold = ("Microsoft YaHei", base_size, "bold")
        self.font_large = ("Microsoft YaHei", large_size, "bold")
        self.font_small = ("Microsoft YaHei", small_size)

        # 设置 Entry, Button, Label, Notebook Tab 的样式
        style.configure("TEntry", font=self.font_normal)
        style.configure("TButton", font=self.font_normal, padding=int(5 * self.SCALE_FACTOR))
        style.configure("TLabel", font=self.font_normal)
        style.configure("TNotebook.Tab", font=self.font_normal, padding=[int(12 * self.SCALE_FACTOR), int(8 * self.SCALE_FACTOR)])
        
        # 【修复】设置 Checkbutton 的自定义样式
        style.configure("Custom.TCheckbutton", font=self.font_normal)
        # ---------------------

        # 主框架
        main_frame = ttk.Frame(self.root, padding=int(20 * self.SCALE_FACTOR))
        main_frame.pack(fill='both', expand=True)
        
        # 标题
        title_label = ttk.Label(main_frame, text="📁 文件压缩分卷与合并解压工具", 
                               font=self.font_large, foreground="#1976d2")
        title_label.pack(pady=(0, int(20 * self.SCALE_FACTOR)))
        
        # 选项卡
        notebook = ttk.Notebook(main_frame)
        notebook.pack(fill='both', expand=True, pady=(0, int(20 * self.SCALE_FACTOR)))
        
        # --- 压缩分卷页面 ---
        frame_compress = ttk.Frame(notebook, padding=int(20 * self.SCALE_FACTOR))
        notebook.add(frame_compress, text="🗜️ 压缩与分卷")
        
        # 源文件
        ttk.Label(frame_compress, text="源文件/文件夹:", font=self.font_bold).grid(row=0, column=0, sticky='w', pady=int(10 * self.SCALE_FACTOR))
        source_entry = ttk.Entry(frame_compress, textvariable=self.source_path, width=60)
        source_entry.grid(row=0, column=1, padx=int(10 * self.SCALE_FACTOR), pady=int(10 * self.SCALE_FACTOR), sticky='ew')
        ttk.Button(frame_compress, text="📂 浏览...", command=self.browse_source, width=12).grid(row=0, column=2, pady=int(10 * self.SCALE_FACTOR))
        
        # 输出前缀
        ttk.Label(frame_compress, text="输出前缀 (含路径):", font=self.font_bold).grid(row=1, column=0, sticky='w', pady=int(10 * self.SCALE_FACTOR))
        prefix_entry = ttk.Entry(frame_compress, textvariable=self.output_prefix, width=60)
        prefix_entry.grid(row=1, column=1, padx=int(10 * self.SCALE_FACTOR), pady=int(10 * self.SCALE_FACTOR), sticky='ew')
        ttk.Button(frame_compress, text="📁 选择位置", command=self.browse_compress_dest, width=12).grid(row=1, column=2, pady=int(10 * self.SCALE_FACTOR))
        ttk.Label(frame_compress, text="例：D:\\Backup\\mydata", font=self.font_small, foreground="gray").grid(row=2, column=1, sticky='w', padx=int(10 * self.SCALE_FACTOR))
        
        # 分卷大小
        ttk.Label(frame_compress, text="分卷大小 (MB):", font=self.font_bold).grid(row=3, column=0, sticky='w', pady=int(10 * self.SCALE_FACTOR))
        size_spin = ttk.Spinbox(frame_compress, from_=1, to=10240, textvariable=self.chunk_size, width=10)
        size_spin.grid(row=3, column=1, sticky='w', padx=int(10 * self.SCALE_FACTOR), pady=int(10 * self.SCALE_FACTOR))
        
        # 【修复】MD5计算复选框 - 使用自定义样式
        ttk.Checkbutton(
            frame_compress,
            text="计算文件MD5校验码",
            variable=self.calculate_md5,
            style="Custom.TCheckbutton"  # 应用自定义样式
        ).grid(row=4, column=0, columnspan=3, sticky='w', pady=int(10 * self.SCALE_FACTOR))
        
        # 按钮
        btn_frame = ttk.Frame(frame_compress)
        btn_frame.grid(row=5, column=0, columnspan=3, pady=int(30 * self.SCALE_FACTOR))
        compress_btn = ttk.Button(btn_frame, text="🚀 开始压缩分卷", command=self.start_compress, width=20)
        compress_btn.pack(side='left', padx=int(10 * self.SCALE_FACTOR))
        
        # --- 合并解压页面 ---
        frame_merge = ttk.Frame(notebook, padding=int(20 * self.SCALE_FACTOR))
        notebook.add(frame_merge, text="📥 合并与解压")
        
        # 分卷前缀
        ttk.Label(frame_merge, text="分卷文件前缀:", font=self.font_bold).grid(row=0, column=0, sticky='w', pady=int(10 * self.SCALE_FACTOR))
        merge_entry = ttk.Entry(frame_merge, textvariable=self.merge_prefix, width=60)
        merge_entry.grid(row=0, column=1, padx=int(10 * self.SCALE_FACTOR), pady=int(10 * self.SCALE_FACTOR), sticky='ew')
        ttk.Button(frame_merge, text="📄 选择分卷", command=self.browse_merge_source, width=12).grid(row=0, column=2, pady=int(10 * self.SCALE_FACTOR))
        ttk.Label(frame_merge, text="自动识别 .part.001 等", font=self.font_small, foreground="gray").grid(row=1, column=1, sticky='w', padx=int(10 * self.SCALE_FACTOR))
        
        # 输出目录
        ttk.Label(frame_merge, text="解压目标目录:", font=self.font_bold).grid(row=2, column=0, sticky='w', pady=int(10 * self.SCALE_FACTOR))
        dest_entry = ttk.Entry(frame_merge, textvariable=self.merge_output, width=60)
        dest_entry.grid(row=2, column=1, padx=int(10 * self.SCALE_FACTOR), pady=int(10 * self.SCALE_FACTOR), sticky='ew')
        ttk.Button(frame_merge, text="📁 浏览...", command=self.browse_merge_dest, width=12).grid(row=2, column=2, pady=int(10 * self.SCALE_FACTOR))
        
        # 按钮
        btn_frame2 = ttk.Frame(frame_merge)
        btn_frame2.grid(row=3, column=0, columnspan=3, pady=int(30 * self.SCALE_FACTOR))
        merge_btn = ttk.Button(btn_frame2, text="🔄 开始合并解压", command=self.start_merge, width=20)
        merge_btn.pack(side='left', padx=int(10 * self.SCALE_FACTOR))
        
        # --- 日志与进度区域 ---
        log_frame = ttk.LabelFrame(main_frame, text="📋 操作日志", padding=int(10 * self.SCALE_FACTOR))
        log_frame.pack(fill='both', expand=True, pady=(0, int(10 * self.SCALE_FACTOR)))
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=12, state='disabled', 
                                                 font=self.font_normal, bg="#f8f9fa")
        self.log_text.pack(fill='both', expand=True)
        
        # 进度条
        progress_frame = ttk.Frame(main_frame)
        progress_frame.pack(fill='x', pady=(0, int(10 * self.SCALE_FACTOR)))
        
        self.progress_var = tk.IntVar()
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress_var, maximum=100, length=int(600 * self.SCALE_FACTOR))
        self.progress_bar.pack(side='left', fill='x', expand=True)
        
        self.progress_label = ttk.Label(progress_frame, text="0%", width=5, font=self.font_small)
        self.progress_label.pack(side='right', padx=(int(10 * self.SCALE_FACTOR), 0))
        
        # 绑定进度更新
        self.progress_var.trace('w', self.update_progress_label)

    def update_progress_label(self, *args):
        self.progress_label.config(text=f"{self.progress_var.get()}%")

    def browse_source(self):
        path = filedialog.askopenfilename(title="选择要压缩的文件")
        if not path:
            path = filedialog.askdirectory(title="选择要压缩的文件夹")
        if path:
            self.source_path.set(path)
            if not self.output_prefix.get():
                dirname = os.path.dirname(path)
                basename = os.path.basename(path)
                self.output_prefix.set(os.path.join(dirname, f"{basename}_backup"))

    def browse_compress_dest(self):
        initial_dir = os.path.dirname(self.output_prefix.get()) or os.getcwd()
        path = filedialog.askdirectory(initialdir=initial_dir, title="选择分卷保存目录")
        if path:
            basename = os.path.basename(self.output_prefix.get()) if self.output_prefix.get() else "backup"
            self.output_prefix.set(os.path.join(path, basename))

    def browse_merge_source(self):
        file_path = filedialog.askopenfilename(title="选择第一个分卷文件 (.part.001)", 
                                             filetypes=[("Tar Parts", "*.part.*"), ("All Files", "*.*")])
        if file_path:
            match = re.search(r'(.*)\.part\.\d+', file_path)
            if match:
                self.merge_prefix.set(match.group(1))
            else:
                self.merge_prefix.set(file_path)

    def browse_merge_dest(self):
        path = filedialog.askdirectory(title="选择解压目标目录")
        if path:
            self.merge_output.set(path)

    def start_compress(self):
        source = self.source_path.get()
        prefix = self.output_prefix.get()
        size = self.chunk_size.get()
        calc_md5 = self.calculate_md5.get() # 获取复选框状态

        if not source or not os.path.exists(source):
            messagebox.showerror("错误", "请选择有效的源文件或文件夹！")
            return
        if not prefix:
            messagebox.showerror("错误", "请设置输出前缀！")
            return

        self.log_text.delete('1.0', 'end')
        self.progress_var.set(0)
        
        thread = threading.Thread(target=compress_and_split_logic, 
                                args=(source, prefix, size, calc_md5, self.log_text, self.progress_var, self.root))
        thread.daemon = True
        thread.start()

    def start_merge(self):
        prefix = self.merge_prefix.get()
        out_dir = self.merge_output.get()

        if not prefix:
            messagebox.showerror("错误", "请输入分卷文件前缀！")
            return
        if not out_dir:
            messagebox.showerror("错误", "请选择解压目标目录！")
            return

        self.log_text.delete('1.0', 'end')
        self.progress_var.set(0)

        thread = threading.Thread(target=merge_and_extract_logic, 
                                args=(prefix, out_dir, self.log_text, self.progress_var, self.root))
        thread.daemon = True
        thread.start()

if __name__ == "__main__":
    root = tk.Tk()
    
    # 设置高DPI支持
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except:
        pass
    
    # 设置主题
    style = ttk.Style()
    style.theme_use('vista')  # Windows Vista风格，更现代
    
    app = ModernBackupApp(root)
    root.mainloop()