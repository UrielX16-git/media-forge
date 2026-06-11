"""
Video to Audio Converter
========================
Aplicación de escritorio portátil.
Usa FFmpeg para el procesamiento y CustomTkinter para la interfaz gráfica.
"""

import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog, messagebox
import os
import sys
import subprocess
import threading
import json
import time
from typing import Optional, Dict, List


APP_NAME = "Video to Audio"
APP_VERSION = "1.0.0"
WINDOW_WIDTH = 1000
WINDOW_HEIGHT = 700

VIDEO_EXTENSIONS = {
    '.mp4', '.mkv', '.avi', '.mov', '.webm', '.flv',
    '.wmv', '.m4v', '.ts', '.mpg', '.mpeg', '.3gp', '.vob',
}

CODEC_TO_EXT = {
    'aac': '.m4a', 'mp3': '.mp3', 'opus': '.opus', 'vorbis': '.ogg',
    'flac': '.flac', 'pcm_s16le': '.wav', 'pcm_s24le': '.wav',
    'pcm_f32le': '.wav', 'wmav2': '.wma', 'ac3': '.ac3',
    'eac3': '.eac3', 'dts': '.dts', 'alac': '.m4a',
}

CODEC_COLORS = {
    'mp3': '#3b82f6', 'aac': '#8b5cf6', 'opus': '#f59e0b',
    'vorbis': '#22c55e', 'flac': '#06b6d4', 'alac': '#06b6d4',
    'pcm_s16le': '#64748b', 'pcm_s24le': '#64748b', 'pcm_f32le': '#64748b',
    'ac3': '#ef4444', 'eac3': '#ef4444', 'dts': '#f97316', 'wmav2': '#94a3b8',
}

FORMAT_OPTIONS = {
    "Original (Sin Pérdida)": {"codec": "copy",        "ext": None},
    ".mp3":             {"codec": "libmp3lame",   "ext": ".mp3"},
    ".m4a":             {"codec": "aac",          "ext": ".m4a"},
    ".wav":             {"codec": "pcm_s16le",    "ext": ".wav"},
    ".flac":           {"codec": "flac",         "ext": ".flac"},
    ".ogg":      {"codec": "libvorbis",    "ext": ".ogg"},
}

QUALITY_OPTIONS = [
    "Original",
    "320 kbps",
    "256 kbps",
    "192 kbps",
    "128 kbps",
    "96 kbps",
    "64 kbps",
]

# Formatos en los que NO se aplica selector de calidad
LOSSLESS_FORMATS = {".wav", ".flac", "Original (Sin Pérdida)"}

# Controla si se recrea la estructura de carpetas de origen dentro de la carpeta 'convertidos'
PRESERVE_DIRECTORY_STRUCTURE = True

# Nombre de la carpeta donde se guardarán los resultados convertidos
OUTPUT_FOLDER_NAME = "Convertidos"

def get_bundled_path(name: str) -> str:
    """Devuelve la ruta al ejecutable, o cae al PATH del sistema."""
    if getattr(sys, 'frozen', False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))

    path = os.path.join(base, name)
    if os.path.exists(path):
        return path
    return name.replace('.exe', '') if sys.platform != 'win32' else name


def _creation_flags() -> int:
    """Devuelve CREATE_NO_WINDOW en Windows para ocultar la consola de ffmpeg."""
    return subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0


def probe_audio(filepath: str) -> Optional[Dict]:
    """Obtiene la info de un archivo de video."""
    try:
        ffprobe = get_bundled_path('ffprobe.exe')
        cmd = [
            ffprobe, '-v', 'quiet', '-print_format', 'json',
            '-show_streams', '-select_streams', 'a:0',
            '-show_format', filepath,
        ]
        result = subprocess.run(
            cmd, capture_output=True, text=True,
            creationflags=_creation_flags(), timeout=15,
        )
        data = json.loads(result.stdout)
        if not data.get('streams'):
            return None

        stream = data['streams'][0]
        codec = stream.get('codec_name', 'unknown')

        bitrate = stream.get('bit_rate')
        if bitrate:
            bitrate = int(bitrate) // 1000
        else:
            fmt_br = data.get('format', {}).get('bit_rate')
            if fmt_br:
                bitrate = int(fmt_br) // 1000
            else:
                bitrate = None

        duration = float(
            stream.get('duration', 0)
            or data.get('format', {}).get('duration', 0)
            or 0
        )

        return {
            'codec': codec,
            'bitrate': bitrate,
            'duration': duration,
            'sample_rate': stream.get('sample_rate', ''),
            'channels': stream.get('channels', 0),
            'ext': CODEC_TO_EXT.get(codec, '.mka'),
        }
    except Exception:
        return None


def format_duration(seconds: float) -> str:
    """Formatea segundos en MM:SS o HH:MM:SS."""
    if seconds <= 0:
        return "--:--"
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_size(size_bytes: int) -> str:
    """Formatea bytes en un string legible (KB, MB, GB)."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 ** 2:
        return f"{size_bytes / 1024:.0f} KB"
    elif size_bytes < 1024 ** 3:
        return f"{size_bytes / 1024 ** 2:.1f} MB"
    return f"{size_bytes / 1024 ** 3:.2f} GB"


def get_unique_path(filepath: str) -> str:
    """Devuelve una ruta única. Si el archivo ya existe"""
    if not os.path.exists(filepath):
        return filepath
    base, ext = os.path.splitext(filepath)
    counter = 1
    while os.path.exists(f"{base} ({counter}){ext}"):
        counter += 1
    return f"{base} ({counter}){ext}"



class FileItemWidget(ctk.CTkFrame):
    """Un archivo en la lista."""

    def __init__(self, master, filepath: str, index: int, display_name: Optional[str] = None, **kwargs):
        self._base_fg = ("gray92", "gray17") if index % 2 == 0 else ("gray88", "gray20")
        super().__init__(master, fg_color=self._base_fg, corner_radius=8, height=46, **kwargs)

        self.filepath = filepath
        self.filename = os.path.basename(filepath)
        self.display_name = display_name if display_name else self.filename
        self.audio_info: Optional[Dict] = None
        self.selected = ctk.BooleanVar(value=True)

        self.pack_propagate(False)
        self.grid_columnconfigure(1, weight=1)

        # Checkbox
        self.checkbox = ctk.CTkCheckBox(
            self, text="", variable=self.selected,
            width=24, checkbox_width=20, checkbox_height=20, corner_radius=4,
        )
        self.checkbox.grid(row=0, column=0, padx=(12, 4), pady=10)

        # Nombre del archivo
        self.name_label = ctk.CTkLabel(
            self, text=self.display_name,
            font=ctk.CTkFont(size=13), anchor="w",
        )
        self.name_label.grid(row=0, column=1, padx=(4, 10), pady=10, sticky="w")

        # Tamaño del archivo
        try:
            fsize = os.path.getsize(filepath)
            size_str = format_size(fsize)
        except OSError:
            size_str = ""
        self.size_label = ctk.CTkLabel(
            self, text=size_str,
            font=ctk.CTkFont(size=11), text_color="gray50",
        )
        self.size_label.grid(row=0, column=2, padx=(0, 8), pady=10)

        # Contenedor de info de audio
        self.info_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.info_frame.grid(row=0, column=3, padx=(0, 12), pady=10, sticky="e")

        # Indicador de carga
        self.loading_label = ctk.CTkLabel(
            self.info_frame, text="analizando…",
            font=ctk.CTkFont(size=11), text_color="gray50",
        )
        self.loading_label.pack(side="right")

    def update_info(self, info: Optional[Dict]):
        """Actualiza la UI con la info obtenida de ffprobe."""
        self.audio_info = info
        self.loading_label.destroy()

        if info is None:
            lbl = ctk.CTkLabel(
                self.info_frame, text="Sin audio",
                font=ctk.CTkFont(size=11), text_color="#ef4444",
            )
            lbl.pack(side="right")
            self.selected.set(False)
            self.checkbox.configure(state="disabled")
            return

        # Duración
        ctk.CTkLabel(
            self.info_frame, text=format_duration(info['duration']),
            font=ctk.CTkFont(size=11), text_color="gray50",
        ).pack(side="right", padx=(8, 0))

        # Bitrate
        if info['bitrate']:
            ctk.CTkLabel(
                self.info_frame, text=f"{info['bitrate']} kbps",
                font=ctk.CTkFont(size=11), text_color="gray50",
            ).pack(side="right", padx=(8, 0))

        # Badge del codec
        codec_display = info['codec'].upper()
        color = CODEC_COLORS.get(info['codec'], '#94a3b8')
        ctk.CTkLabel(
            self.info_frame, text=f"  {codec_display}  ",
            font=ctk.CTkFont(size=10, weight="bold"),
            fg_color=color, corner_radius=4, text_color="white", height=22,
        ).pack(side="right")


# Aplicación principal

class App(ctk.CTk):

    def __init__(self):
        super().__init__()

        
        self.title(f"{APP_NAME} v{APP_VERSION}")
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.minsize(720, 520)

        # Estado
        self.current_dir = os.getcwd()
        self.file_widgets: List[FileItemWidget] = []
        self.is_converting = False
        self._cancel_flag = False

        # Construir UI
        self.current_dir = os.getcwd()
        self.file_widgets: List[FileItemWidget] = []
        self.is_converting = False
        self._cancel_flag = False

        # Construir UI
        self._build_header()
        self._build_folder_bar()
        self._build_file_list()
        self._build_options()
        self._build_progress()
        self._build_actions()

        # Escaneo inicial
        self.scan_directory(self.current_dir)

    # UI

    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color="transparent", height=60)
        header.pack(fill="x", padx=24, pady=(18, 0))
        header.pack_propagate(False)

        ctk.CTkLabel(header, text="🎵", font=ctk.CTkFont(size=28)).pack(
            side="left", padx=(0, 10)
        )
        ctk.CTkLabel(
            header, text=APP_NAME, font=ctk.CTkFont(size=24, weight="bold"),
        ).pack(side="left")
        ctk.CTkLabel(
            header, text=f"v{APP_VERSION}",
            font=ctk.CTkFont(size=12), text_color="gray50",
        ).pack(side="left", padx=(8, 0), pady=(8, 0))

        ctk.CTkLabel(
            header, text="Extrae audio de tus videos fácilmente",
            font=ctk.CTkFont(size=13), text_color="gray50",
        ).pack(side="right")

    def _build_folder_bar(self):
        bar = ctk.CTkFrame(self, corner_radius=10, height=46)
        bar.pack(fill="x", padx=24, pady=(14, 0))
        bar.pack_propagate(False)

        ctk.CTkLabel(bar, text="📁", font=ctk.CTkFont(size=16)).pack(
            side="left", padx=(14, 6)
        )

        self.path_label = ctk.CTkLabel(
            bar, text=self.current_dir,
            font=ctk.CTkFont(size=12), anchor="w",
        )
        self.path_label.pack(side="left", fill="x", expand=True, padx=(0, 10))

        ctk.CTkButton(
            bar, text="Cambiar carpeta", width=135, height=30,
            corner_radius=6, font=ctk.CTkFont(size=12),
            fg_color="transparent", border_width=1,
            command=self._change_folder,
        ).pack(side="right", padx=8, pady=8)

        ctk.CTkButton(
            bar, text="+ Agregar archivos", width=145, height=30,
            corner_radius=6, font=ctk.CTkFont(size=12),
            fg_color="transparent", border_width=1,
            command=self._add_files,
        ).pack(side="right", padx=(0, 4), pady=8)

    def _build_file_list(self):
        # Barra de selección
        select_bar = ctk.CTkFrame(self, fg_color="transparent", height=32)
        select_bar.pack(fill="x", padx=24, pady=(12, 0))
        select_bar.pack_propagate(False)

        self.file_count_label = ctk.CTkLabel(
            select_bar, text="0 archivos encontrados",
            font=ctk.CTkFont(size=12), text_color="gray50",
        )
        self.file_count_label.pack(side="left")

        ctk.CTkButton(
            select_bar, text="Deseleccionar todo", width=140, height=26,
            corner_radius=4, font=ctk.CTkFont(size=11),
            fg_color="transparent", text_color="gray50",
            hover_color=("gray80", "gray30"),
            command=lambda: self._set_all_selected(False),
        ).pack(side="right", padx=(4, 0))

        ctk.CTkButton(
            select_bar, text="Seleccionar todo", width=130, height=26,
            corner_radius=4, font=ctk.CTkFont(size=11),
            fg_color="transparent", text_color="gray50",
            hover_color=("gray80", "gray30"),
            command=lambda: self._set_all_selected(True),
        ).pack(side="right")

        # Lista scrollable
        self.file_list_frame = ctk.CTkScrollableFrame(self, corner_radius=10)
        self.file_list_frame.pack(fill="both", expand=True, padx=24, pady=(6, 0))
        self.file_list_frame.grid_columnconfigure(0, weight=1)

        # Estado vacío
        self.empty_label = ctk.CTkLabel(
            self.file_list_frame,
            text="No se encontraron archivos de video en esta carpeta (máx. 5 niveles de subcarpetas)",
            font=ctk.CTkFont(size=14), text_color="gray50",
        )

    def _build_options(self):
        opts = ctk.CTkFrame(self, fg_color="transparent", height=50)
        opts.pack(fill="x", padx=24, pady=(14, 0))
        opts.pack_propagate(False)

        # Formato
        ctk.CTkLabel(opts, text="Formato:", font=ctk.CTkFont(size=13)).pack(
            side="left"
        )
        self.format_var = ctk.StringVar(value="Original (Sin Pérdida)")
        self.format_menu = ctk.CTkOptionMenu(
            opts, values=list(FORMAT_OPTIONS.keys()),
            variable=self.format_var, width=210, height=32,
            corner_radius=6, font=ctk.CTkFont(size=12),
            command=self._on_format_change,
        )
        self.format_menu.pack(side="left", padx=(8, 16))

        # Calidad
        self.quality_frame = ctk.CTkFrame(opts, fg_color="transparent")

        ctk.CTkLabel(
            self.quality_frame, text="Calidad:", font=ctk.CTkFont(size=13),
        ).pack(side="left")

        self.quality_var = ctk.StringVar(value=QUALITY_OPTIONS[0])
        self.quality_menu = ctk.CTkOptionMenu(
            self.quality_frame, values=QUALITY_OPTIONS,
            variable=self.quality_var, width=200, height=32,
            corner_radius=6, font=ctk.CTkFont(size=12),
        )
        self.quality_menu.pack(side="left", padx=(8, 10))

        self.mono_var = ctk.BooleanVar(value=False)
        self.mono_checkbox = ctk.CTkCheckBox(
            self.quality_frame, text="Convertir a mono",
            variable=self.mono_var, font=ctk.CTkFont(size=12),
            checkbox_width=18, checkbox_height=18,
        )
        self.mono_checkbox.pack(side="left", padx=(10, 0))

        # Oculto por defecto
        self._on_format_change("Original (Sin Pérdida)")

    def _build_progress(self):
        pf = ctk.CTkFrame(self, fg_color="transparent", height=48)
        pf.pack(fill="x", padx=24, pady=(10, 0))
        pf.pack_propagate(False)

        self.progress_bar = ctk.CTkProgressBar(pf, height=8, corner_radius=4)
        self.progress_bar.pack(fill="x", pady=(4, 0))
        self.progress_bar.set(0)

        # Contenedor para etiquetas de estado y tiempo restante
        labels_frame = ctk.CTkFrame(pf, fg_color="transparent")
        labels_frame.pack(fill="x", pady=(4, 0))

        self.status_label = ctk.CTkLabel(
            labels_frame, text="Listo para convertir",
            font=ctk.CTkFont(size=12), text_color="gray50",
        )
        self.status_label.pack(side="left")

        self.eta_label = ctk.CTkLabel(
            labels_frame, text="",
            font=ctk.CTkFont(size=12), text_color="gray50",
        )
        self.eta_label.pack(side="right")

    def _build_actions(self):
        af = ctk.CTkFrame(self, fg_color="transparent", height=58)
        af.pack(fill="x", padx=24, pady=(8, 18))
        af.pack_propagate(False)

        self.convert_btn = ctk.CTkButton(
            af, text="Convertir", width=200, height=44,
            corner_radius=10, font=ctk.CTkFont(size=15, weight="bold"),
            command=self._toggle_convert,
        )
        self.convert_btn.pack(side="right")

        self._btn_fg = self.convert_btn.cget("fg_color")
        self._btn_hover = self.convert_btn.cget("hover_color")

    # Acciones

    def _change_folder(self):
        folder = filedialog.askdirectory(
            title="Seleccionar carpeta con videos",
            initialdir=self.current_dir,
        )
        if folder:
            self.scan_directory(folder)

    def _add_files(self):
        exts = " ".join(f"*{e}" for e in VIDEO_EXTENSIONS)
        files = filedialog.askopenfilenames(
            title="Seleccionar archivos de video",
            filetypes=[("Archivos de video", exts), ("Todos", "*.*")],
            initialdir=self.current_dir,
        )
        if files:
            self._add_file_widgets(list(files))

    def _set_all_selected(self, selected: bool):
        for w in self.file_widgets:
            if w.checkbox.cget("state") != "disabled":
                w.selected.set(selected)

    def _on_format_change(self, value: str):
        if value in LOSSLESS_FORMATS:
            self.quality_frame.pack_forget()
        else:
            self.quality_frame.pack(side="left")

    # Escaneo

    def scan_directory(self, directory: str):
        """Escanea una carpeta buscando archivos recursivamente hasta 5 niveles."""
        self.current_dir = directory
        self.path_label.configure(text=directory)

        # Limpiar lista
        for w in self.file_widgets:
            w.destroy()
        self.file_widgets.clear()
        self.empty_label.pack_forget()

        video_files: List[str] = []

        def scan_recursive(dir_path: str, depth: int):
            try:
                for entry in sorted(os.listdir(dir_path)):
                    full_path = os.path.join(dir_path, entry)
                    if os.path.isdir(full_path):
                        # Evitar la carpeta de salida
                        if entry.lower() == OUTPUT_FOLDER_NAME.lower():
                            continue
                        if depth < 5:
                            scan_recursive(full_path, depth + 1)
                    elif os.path.isfile(full_path):
                        ext = os.path.splitext(entry)[1].lower()
                        if ext in VIDEO_EXTENSIONS:
                            video_files.append(full_path)
            except PermissionError:
                # Omitir de forma silenciosa si no hay permisos para acceder a una carpeta específica
                pass

        try:
            scan_recursive(directory, 0)
        except Exception as e:
            messagebox.showerror(
                "Error", f"Error al acceder a la carpeta:\n{directory}\n{str(e)}"
            )
            return

        if not video_files:
            self.empty_label.pack(pady=40)
            self.file_count_label.configure(text="0 archivos encontrados")
            return

        self._add_file_widgets(video_files)

    def _add_file_widgets(self, filepaths: List[str]):
        start_idx = len(self.file_widgets)
        new_widgets: List[FileItemWidget] = []

        for i, fp in enumerate(filepaths):
            # Evitar duplicados
            if any(w.filepath == fp for w in self.file_widgets):
                continue

            # Calcular ruta relativa si está dentro del directorio actual
            try:
                rel = os.path.relpath(fp, self.current_dir)
                if rel.startswith("..") or os.path.isabs(rel):
                    display_name = os.path.basename(fp)
                else:
                    display_name = rel
            except ValueError:
                display_name = os.path.basename(fp)

            widget = FileItemWidget(self.file_list_frame, fp, start_idx + i, display_name=display_name)
            widget.pack(fill="x", pady=(0, 2))
            self.file_widgets.append(widget)
            new_widgets.append(widget)

        total = len(self.file_widgets)
        self.file_count_label.configure(
            text=f"{total} archivo{'s' if total != 1 else ''} encontrado{'s' if total != 1 else ''}"
        )

        # Analizar audio en segundo plano
        if new_widgets:
            threading.Thread(
                target=self._probe_worker, args=(new_widgets,), daemon=True,
            ).start()

    def _probe_worker(self, widgets: List[FileItemWidget]):
        for w in widgets:
            info = probe_audio(w.filepath)
            self.after(0, w.update_info, info)

    # Conversión

    def _toggle_convert(self):
        if self.is_converting:
            self._cancel_flag = True
            self.convert_btn.configure(text="⏳  Cancelando…", state="disabled")
        else:
            self._start_conversion()

    def _start_conversion(self):
        selected = [w for w in self.file_widgets if w.selected.get()]
        if not selected:
            messagebox.showinfo("Info", "No hay archivos seleccionados para convertir.")
            return

        # Verificar que todos tengan info
        still_loading = [
            w for w in selected
            if w.audio_info is None and w.checkbox.cget("state") != "disabled"
        ]
        if still_loading:
            messagebox.showwarning(
                "Espera",
                "Algunos archivos aún se están analizando.\n"
                "Espera a que termine el análisis antes de convertir."
            )
            return

        self.is_converting = True
        self._cancel_flag = False

        self.convert_btn.configure(
            text="Cancelar", fg_color="#ef4444", hover_color="#dc2626",
        )
        self.format_menu.configure(state="disabled")
        self.quality_menu.configure(state="disabled")
        self.mono_checkbox.configure(state="disabled")

        threading.Thread(
            target=self._convert_worker, args=(selected,), daemon=True,
        ).start()

    def _convert_worker(self, widgets: List[FileItemWidget]):
        total = len(widgets)
        completed = 0
        errors: List[tuple] = []

        format_key = self.format_var.get()
        format_info = FORMAT_OPTIONS[format_key]
        quality_str = self.quality_var.get()
        to_mono = self.mono_var.get()

        # Medición de tiempo y duración total de los archivos
        start_time = time.time()
        total_source_duration = sum(w.audio_info['duration'] for w in widgets if w.audio_info and 'duration' in w.audio_info)
        eta_text = "Tiempo restante: calculando..."

        for i, widget in enumerate(widgets):
            if self._cancel_flag:
                break

            self.after(
                0, self._update_status,
                f"Convirtiendo ({i + 1}/{total}): {widget.filename}",
                i / total,
                eta_text
            )

            try:
                self._convert_single(widget, format_info, quality_str, to_mono)
                completed += 1
            except Exception as exc:
                errors.append((widget.filename, str(exc)))

            # Calcular el tiempo restante estimado
            elapsed_time = time.time() - start_time
            processed_source_duration = sum(widgets[k].audio_info['duration'] for k in range(i + 1) if widgets[k].audio_info and 'duration' in widgets[k].audio_info)

            if processed_source_duration > 0:
                remaining_source_duration = total_source_duration - processed_source_duration
                remaining_time = remaining_source_duration * elapsed_time / processed_source_duration
                eta_text = f"Tiempo restante: {format_duration(remaining_time)}"
            else:
                # Fallback por cantidad de archivos
                remaining_files = total - (i + 1)
                remaining_time = elapsed_time * remaining_files / (i + 1)
                eta_text = f"Tiempo restante: {format_duration(remaining_time)}"

            self.after(
                0, self._update_status,
                f"Convirtiendo ({i + 1}/{total}): {widget.filename}",
                (i + 1) / total,
                eta_text
            )

        was_cancelled = self._cancel_flag
        self.after(0, self._conversion_done, completed, total, errors, was_cancelled)

    def _convert_single(self, widget: FileItemWidget, format_info: Dict, quality_str: str, to_mono: bool):
        """Convierte un solo archivo usando FFmpeg."""
        input_path = widget.filepath

        # Determinar extensión de salida
        if format_info['ext'] is None:
            ext = widget.audio_info['ext'] if widget.audio_info else '.mka'
        else:
            ext = format_info['ext']

        # Localizar el destino bajo la carpeta de resultados
        root_dir = self.current_dir
        if PRESERVE_DIRECTORY_STRUCTURE:
            try:
                rel_path = os.path.relpath(input_path, root_dir)
                if not (rel_path.startswith("..") or os.path.isabs(rel_path)):
                    # El archivo está bajo la carpeta actual
                    rel_dir, filename = os.path.split(rel_path)
                    target_dir = os.path.join(root_dir, OUTPUT_FOLDER_NAME, rel_dir)
                else:
                    filename = os.path.basename(input_path)
                    target_dir = os.path.join(root_dir, OUTPUT_FOLDER_NAME)
            except ValueError:
                filename = os.path.basename(input_path)
                target_dir = os.path.join(root_dir, OUTPUT_FOLDER_NAME)
        else:
            filename = os.path.basename(input_path)
            target_dir = os.path.join(root_dir, OUTPUT_FOLDER_NAME)

        # Asegurar que el directorio de salida existe
        os.makedirs(target_dir, exist_ok=True)

        base_name = os.path.splitext(filename)[0]
        output_path = get_unique_path(os.path.join(target_dir, base_name + ext))

        # Construir comando ffmpeg
        ffmpeg = get_bundled_path('ffmpeg.exe')
        cmd = [ffmpeg, '-i', input_path, '-vn', '-y']

        if format_info['codec'] == 'copy':
            cmd.extend(['-acodec', 'copy'])
        else:
            cmd.extend(['-acodec', format_info['codec']])
            # Bitrate solo para codecs lossy
            if format_info['codec'] not in ('pcm_s16le', 'pcm_s24le', 'flac'):
                if quality_str == "Original":
                    # Usar el bitrate nativo del archivo fuente
                    if widget.audio_info and widget.audio_info.get('bitrate'):
                        cmd.extend(['-b:a', f"{widget.audio_info['bitrate']}k"])
                    # Si no se conoce, ffmpeg usará el default del codec
                else:
                    bitrate = quality_str.split(" ")[0]
                    cmd.extend(['-b:a', f'{bitrate}k'])
            if to_mono:
                cmd.extend(['-ac', '1'])

        cmd.append(output_path)

        process = subprocess.run(
            cmd, capture_output=True, text=True,
            creationflags=_creation_flags(),
        )

        if process.returncode != 0:
            # Limpiar archivo parcial si existe
            if os.path.exists(output_path):
                try:
                    os.remove(output_path)
                except OSError:
                    pass
            err_msg = process.stderr[-500:] if process.stderr else "Error desconocido"
            raise RuntimeError(err_msg)

    def _update_status(self, text: str, progress: float, eta_text: str = ""):
        self.status_label.configure(text=text)
        self.progress_bar.set(max(0.0, min(1.0, progress)))
        self.eta_label.configure(text=eta_text)

    def _conversion_done(
        self, completed: int, total: int, errors: list, was_cancelled: bool,
    ):
        """Llamada cuando termina (o se cancela) la conversión."""
        self.is_converting = False
        self._cancel_flag = False
        self.eta_label.configure(text="")

        # Restaurar botón
        self.convert_btn.configure(
            text="Convertir",
            fg_color=self._btn_fg,
            hover_color=self._btn_hover,
            state="normal",
        )
        self.format_menu.configure(state="normal")
        self.quality_menu.configure(state="normal")
        self.mono_checkbox.configure(state="normal")

        if errors:
            error_msg = "\n".join(
                f"• {name}: {err[:100]}" for name, err in errors[:5]
            )
            if len(errors) > 5:
                error_msg += f"\n… y {len(errors) - 5} más"
            self.status_label.configure(
                text=f"{completed}/{total} convertidos  ·  {len(errors)} errores"
            )
            messagebox.showwarning(
                "Conversión parcial",
                f"Se convirtieron {completed} de {total} archivos.\n\nErrores:\n{error_msg}",
            )
        elif was_cancelled:
            self.status_label.configure(
                text=f"Cancelado. {completed}/{total} convertidos."
            )
            self.progress_bar.set(0)
        else:
            self.status_label.configure(
                text=f"¡{completed} archivo{'s' if completed != 1 else ''} "
                     f"convertido{'s' if completed != 1 else ''} exitosamente!"
            )
            self.progress_bar.set(1)


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("green")

    app = App()
    app.mainloop()
