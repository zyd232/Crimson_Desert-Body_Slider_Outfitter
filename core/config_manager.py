"""
Body Slider Outfitter - 配置管理器

职责：
- 统一管理 config.json 的读写。
- 为各模块提供集中访问配置项的接口（窗口大小、语言、路径、参数等）。
- 参考 Body Slider Pro 的设计方式。
"""

import json
import os
import glob
from typing import Any, Dict, List, Optional


class ConfigManager:
    """
    单例风格的配置管理器，负责：
    - 从 config.json 加载配置
    - 写入配置（保持已有键不被覆盖）
    - 对外提供默认值与类型安全的访问方法
    - 管理角色标签（char_id）和多角色配置
    """

    # 内置默认角色，不依赖 char_config/ 目录中的 json 文件
    DEFAULT_WORKSPACE_ID = "workspace"

    DEFAULT_WINDOW_WIDTH = 1600
    DEFAULT_WINDOW_HEIGHT = 960

    # Default parameters
    DEFAULT_FIT_THRESHOLD = 0.12
    DEFAULT_PUSH_OFFSET = 0.0005
    # SDF and GPU acceleration defaults
    DEFAULT_USE_SDF = False
    DEFAULT_ENABLE_GPU = False
    DEFAULT_SDF_CAPTURE_RADIUS = 0.0010
    DEFAULT_SDF_ITERATIONS = 3
    # Deformation algorithm selection: "idw", "rmls", "bsw"
    DEFAULT_DEFORM_ALGO = "rmls"
    # Penetration fix defaults (Octree-based)
    DEFAULT_USE_PENETRATION_FIX = False
    DEFAULT_PENETRATION_FIX_PUSH_OFFSET = 0.001
    DEFAULT_PENETRATION_FIX_MAX_ITERATIONS = 8
    DEFAULT_PENETRATION_FIX_SMOOTH_ITERATIONS = 2

    # Parallel processing defaults
    # - Auto mode: min(max(1, cpu_count or 4), 8)
    # - Clamped between 1 and 16 for safety

    def __init__(self, root_dir: str):
        self.root_dir = root_dir
        self.config_path = os.path.join(root_dir, "config.json")
        self._cache: Dict[str, Any] = {}
        self._load()

    # ---------- 内部方法 ----------

    def _load(self):
        """
        从文件加载配置到缓存；如果文件不存在或损坏，则使用空配置。
        """
        self._cache = {}
        if not os.path.exists(self.config_path):
            return
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                self._cache = data
        except Exception:
            self._cache = {}

    def _save(self):
        """
        将缓存写入 config.json，确保目录存在。
        """
        os.makedirs(os.path.dirname(self.config_path) or ".", exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self._cache, f, ensure_ascii=False, indent=2)

    def get(self, key: str, default: Any = None) -> Any:
        """
        读取配置项。
        """
        return self._cache.get(key, default)

    def set(self, key: str, value: Any):
        """
        写入配置项并立即持久化。
        """
        self._cache[key] = value
        self._save()

    # ---------- 路径工具（相对/绝对） ----------

    def to_relative(self, path: str) -> str:
        """
        将绝对路径转换为相对于 root_dir 的路径；
        若无法相对化，则返回原始路径。
        """
        if not path:
            return path
        try:
            return os.path.relpath(path, self.root_dir)
        except Exception:
            return path

    def to_absolute(self, rel_path: str) -> str:
        """
        将相对路径（基于 root_dir）转为绝对路径；
        如果已经是绝对路径，则直接返回。
        """
        if not rel_path:
            return rel_path
        if os.path.isabs(rel_path):
            return rel_path
        return os.path.join(self.root_dir, rel_path)

    # ---------- 窗口配置 ----------

    def load_window_size(self) -> tuple:
        """
        加载窗口尺寸 (width, height)。
        如果配置缺失或数值不合理，则使用默认值。
        """
        w = self.get("window_width", self.DEFAULT_WINDOW_WIDTH)
        h = self.get("window_height", self.DEFAULT_WINDOW_HEIGHT)

        # 基本校验，防止极端值
        try:
            w = int(w)
            h = int(h)
        except (TypeError, ValueError):
            w = self.DEFAULT_WINDOW_WIDTH
            h = self.DEFAULT_WINDOW_HEIGHT

        if w < 800:
            w = self.DEFAULT_WINDOW_WIDTH
        if h < 500:
            h = self.DEFAULT_WINDOW_HEIGHT

        return w, h

    def save_window_size(self, width: int, height: int):
        """
        保存窗口尺寸。
        """
        self.set("window_width", width)
        self.set("window_height", height)

    # ---------- 语言配置 ----------

    def load_lang(self) -> Optional[str]:
        """
        读取当前语言。
        """
        return self.get("lang")

    def save_lang(self, lang: str):
        """
        保存当前语言。
        """
        self.set("lang", lang)

    # ---------- 路径配置（相对路径存储） ----------

    def load_original_body_path(self) -> str:
        rel = self.get("original_body_path")
        return self.to_absolute(rel) if rel else ""

    def save_original_body_path(self, path: str):
        if not path:
            self._cache.pop("original_body_path", None)
        else:
            self._cache["original_body_path"] = self.to_relative(path)
        self._save()

    # ---------- Target Body: activated (clicked) file ----------

    def load_target_body_path(self) -> str:
        """
        Backward-compatible getter.
        Now maps to activated_target_body_path if present;
        otherwise falls back to legacy target_body_path.
        """
        v = self.get("activated_target_body_path")
        if v:
            return self.to_absolute(v)
        rel = self.get("target_body_path")
        return self.to_absolute(rel) if rel else ""

    def save_target_body_path(self, path: str):
        """
        Backward-compatible setter.
        Now stores as activated_target_body_path.
        """
        if not path:
            self._cache.pop("activated_target_body_path", None)
            self._cache.pop("target_body_path", None)
        else:
            self._cache["activated_target_body_path"] = self.to_relative(path)
        self._save()

    # ---------- Activated (clicked) Target Body ----------

    def load_activated_target_body_path(self) -> str:
        try:
            rel = self.get("activated_target_body_path")
            if not rel:
                return ""
            path = self.to_absolute(rel)
            if not path or not os.path.isfile(path):
                # 文件不存在则清除记录，避免残留无效路径
                self._cache.pop("activated_target_body_path", None)
                self._save()
                return ""
            return path
        except Exception:
            # 保证不抛错：异常时直接清除该记录
            self._cache.pop("activated_target_body_path", None)
            try:
                self._save()
            except Exception:
                pass
            return ""

    def save_activated_target_body_path(self, path: str):
        try:
            if not path:
                self._cache.pop("activated_target_body_path", None)
            else:
                self._cache["activated_target_body_path"] = self.to_relative(path)
            self._save()
        except Exception:
            # 保证不抛错
            pass

    # ---------- Activated (clicked) Outfit in Outfit Queue ----------

    def load_activated_outfit_path(self) -> str:
        try:
            rel = self.get("activated_outfit_path")
            if not rel:
                return ""
            path = self.to_absolute(rel)
            if not path or not os.path.isfile(path):
                # 文件不存在则清除记录
                self._cache.pop("activated_outfit_path", None)
                self._save()
                return ""
            return path
        except Exception:
            # 保证不抛错：异常时直接清除该记录
            self._cache.pop("activated_outfit_path", None)
            try:
                self._save()
            except Exception:
                pass
            return ""

    def save_activated_outfit_path(self, path: str):
        try:
            if not path:
                self._cache.pop("activated_outfit_path", None)
            else:
                self._cache["activated_outfit_path"] = self.to_relative(path)
            self._save()
        except Exception:
            # 保证不抛错
            pass

    # ---------- 参数配置 ----------

    def load_fit_threshold(self) -> float:
        v = self.get("fit_threshold")
        # backward compat: read old key if present
        if v is None:
            v = self.get("max_distance")
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = None
        # Treat None or zero/negative as invalid -> use default
        if v is None or v <= 0:
            return self.DEFAULT_FIT_THRESHOLD
        return v

    def save_fit_threshold(self, value: float):
        self.set("fit_threshold", float(value))

    def load_push_offset(self) -> float:
        v = self.get("push_offset")
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = None
        if v is None:
            return self.DEFAULT_PUSH_OFFSET
        return v

    def save_push_offset(self, value: float):
        self.set("push_offset", float(value))

    # ---------- use_sdf（SDF 高级算法开关） ----------

    def load_use_sdf(self) -> bool:
        return bool(self.get("use_sdf", self.DEFAULT_USE_SDF))

    def save_use_sdf(self, value: bool):
        self.set("use_sdf", bool(value))

    # ---------- enable_gpu（GPU 加速开关） ----------

    def load_enable_gpu(self) -> bool:
        return bool(self.get("enable_gpu", self.DEFAULT_ENABLE_GPU))

    def save_enable_gpu(self, value: bool):
        self.set("enable_gpu", bool(value))

    # ---------- deform_algo（主形变算法选择：idw / rmls / bsw） ----------

    def load_deform_algo(self) -> str:
        value = self.get("deform_algo")
        if value in ("idw", "rmls", "bsw"):
            return str(value)
        # Backward compatibility: if old boolean use_rmls == True, map to "rmls"
        if value is None:
            old_flag = self.get("use_rmls")
            if old_flag is True:
                return "rmls"
        return self.DEFAULT_DEFORM_ALGO

    def save_deform_algo(self, value: str):
        # Normalize and validate
        v = str(value).lower().strip()
        if v not in ("idw", "rmls", "bsw"):
            v = self.DEFAULT_DEFORM_ALGO
        self.set("deform_algo", v)

    # ---------- SDF Capture Radius ----------

    def load_sdf_capture_radius(self) -> float:
        v = self.get("sdf_capture_radius")
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = None
        if v is None or v <= 0:
            return self.DEFAULT_SDF_CAPTURE_RADIUS
        return v

    def save_sdf_capture_radius(self, value: float):
        self.set("sdf_capture_radius", float(value))

    # ---------- SDF Iterations ----------

    def load_sdf_iterations(self) -> int:
        v = self.get("sdf_iterations")
        try:
            v = int(v)
        except (TypeError, ValueError):
            v = None
        if v is None or v <= 0:
            return self.DEFAULT_SDF_ITERATIONS
        return v

    def save_sdf_iterations(self, value: int):
        self.set("sdf_iterations", int(value))

    # ---------- Penetration Fix (Octree-based) ----------

    def load_use_penetration_fix(self) -> bool:
        return bool(self.get("use_penetration_fix", self.DEFAULT_USE_PENETRATION_FIX))

    def save_use_penetration_fix(self, value: bool):
        self.set("use_penetration_fix", bool(value))

    def load_penetration_fix_push_offset(self) -> float:
        v = self.get("penetration_fix_push_offset")
        try:
            v = float(v)
        except (TypeError, ValueError):
            v = None
        if v is None or v <= 0:
            return self.DEFAULT_PENETRATION_FIX_PUSH_OFFSET
        return v

    def save_penetration_fix_push_offset(self, value: float):
        self.set("penetration_fix_push_offset", float(value))

    def load_penetration_fix_max_iterations(self) -> int:
        v = self.get("penetration_fix_max_iterations")
        try:
            v = int(v)
        except (TypeError, ValueError):
            v = None
        if v is None or v <= 0:
            return self.DEFAULT_PENETRATION_FIX_MAX_ITERATIONS
        return v

    def save_penetration_fix_max_iterations(self, value: int):
        self.set("penetration_fix_max_iterations", int(value))

    def load_penetration_fix_smooth_iterations(self) -> int:
        v = self.get("penetration_fix_smooth_iterations")
        try:
            v = int(v)
        except (TypeError, ValueError):
            v = None
        if v is None or v <= 0:
            return self.DEFAULT_PENETRATION_FIX_SMOOTH_ITERATIONS
        return v

    def save_penetration_fix_smooth_iterations(self, value: int):
        self.set("penetration_fix_smooth_iterations", int(value))

    # ---------- 相机位置配置（含 wireframe 状态） ----------

    def load_camera_position(self):
        """
        加载相机位置（用于3D预览区）。
        返回 [eye, target] 或 None。
        """
        return self.get("camera_position")

    def save_camera_position(self, camera_position):
        """
        保存相机位置到 config.json。
        camera_position 格式: [eye, target] 或等价结构。
        """
        if camera_position is None:
            self._cache.pop("camera_position", None)
        else:
            self._cache["camera_position"] = camera_position
        self._save()

    def load_wireframe_enabled(self):
        """
        加载 wireframe（线框模式）状态。
        """
        return bool(self.get("wireframe_enabled", False))

    def save_wireframe_enabled(self, enabled: bool):
        """
        保存 wireframe 状态到 config.json。
        """
        self.set("wireframe_enabled", bool(enabled))

    # ---------- 批量处理：自动跳过已处理的文件 ----------

    def load_skip_completed(self) -> bool:
        """
        加载“自动跳过已处理的文件”选项。
        默认开启（True），除非用户显式在 config.json 中设为 false。
        """
        return bool(self.get("skip_completed", True))

    def save_skip_completed(self, value: bool):
        """
        保存“自动跳过已处理的文件”选项。
        """
        self.set("skip_completed", bool(value))

    # ---------- show_original_body（显示原始身体 / 隐藏目标身体） ----------

    def load_show_original_body(self) -> bool:
        """
        加载“显示原始身体 / 隐藏目标身体”选项。
        默认关闭（False）。
        """
        return bool(self.get("show_original_body", False))

    def save_show_original_body(self, value: bool):
        """
        保存“显示原始身体 / 隐藏目标身体”选项。
        """
        self.set("show_original_body", bool(value))

    # ---------- 并行处理配置 ----------

    @staticmethod
    def compute_auto_workers() -> int:
        """
        根据 CPU 核心数自动计算合理的并行线程数：
        - 上限 8，避免过度占用系统；
        - 下限 1，保证低配设备可用。
        """
        try:
            import os
            cpu = os.cpu_count() or 4
            return min(max(1, cpu), 8)
        except Exception:
            return 2

    def load_max_workers(self) -> int:
        """
        加载并行线程数：
        - 若为 0 或 "auto"，则按 CPU 核心数自动计算；
        - 若为固定整数，则限制在 [1, 16]；
        - 异常时回退到自动计算值。
        """
        v = self.get("max_workers")
        if v in (0, "0", "auto", "Auto", "AUTO"):
            return self.compute_auto_workers()
        try:
            w = int(v)
            return min(max(1, w), 16)
        except (TypeError, ValueError):
            return self.compute_auto_workers()

    def save_max_workers(self, value: int):
        """
        保存并行线程数。
        0 表示"自动"，实际值在 load_max_workers 中动态计算。
        """
        v = max(0, min(int(value), 16))
        self.set("max_workers", v)

    # ---------- 角色标签管理 ----------

    @staticmethod
    def is_workspace(char_id: str) -> bool:
        """
        判断给定的 char_id 是否为内置的 workspace 默认角色。
        workspace 是特殊的内置角色，不依赖 char_config/ 目录中的 json 文件，
        且不可被删除。
        """
        return char_id == ConfigManager.DEFAULT_WORKSPACE_ID

    def scan_char_ids(self) -> List[str]:
        """
        扫描 char_config/ 目录下所有 {char_id}.json 文件，
        返回 char_id 列表（始终包含内置的 workspace 角色）。
        """
        char_config_dir = os.path.join(self.root_dir, "char_config")
        char_ids = []
        if os.path.isdir(char_config_dir):
            for fname in os.listdir(char_config_dir):
                if fname.lower().endswith(".json"):
                    char_id = fname[:-5]  # remove .json
                    # 避免与内置 workspace 重复
                    if char_id != self.DEFAULT_WORKSPACE_ID:
                        char_ids.append(char_id)
        # 始终包含 workspace，放在最前面
        result = [self.DEFAULT_WORKSPACE_ID]
        result.extend(sorted(char_ids))
        return result

    def load_char_config(self, char_id: str) -> Dict[str, Any]:
        """
        加载 char_config/{char_id}.json 并返回其内容。
        如果文件不存在或损坏，返回空 dict。
        """
        path = os.path.join(self.root_dir, "char_config", f"{char_id}.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def get_char_name(self, char_id: str) -> str:
        """
        获取角色显示名称。
        
        - 对于内置 workspace: 返回 "__workspace__" 特殊标记（调用方需通过 T 翻译）。
        - 对于普通角色: 从 char_config/{char_id}.json 中读取 character -> name。
        - 如果缺失，返回 char_id 本身。
        """
        if self.is_workspace(char_id):
            return "__workspace__"
        cfg = self.load_char_config(char_id)
        try:
            name = cfg["character"]["name"]
            if name and isinstance(name, str):
                return name
        except (KeyError, TypeError):
            pass
        return char_id

    def load_active_char_id(self) -> str:
        """
        读取当前激活的角色标签 char_id。
        如果配置中不存在或 char_id 无效，返回空字符串。
        内置 workspace 角色不依赖配置文件，直接返回。
        """
        char_id = self.get("active_char_id", "")
        if not char_id:
            return ""
        # 内置 workspace 不需要配置文件验证
        if self.is_workspace(char_id):
            return str(char_id)
        # 验证该 char_id 的配置文件是否存在
        cfg_path = os.path.join(self.root_dir, "char_config", f"{char_id}.json")
        if not os.path.isfile(cfg_path):
            return ""
        return str(char_id)

    def save_active_char_id(self, char_id: str):
        """
        保存当前激活的角色标签 char_id。
        """
        if not char_id:
            self._cache.pop("active_char_id", None)
        else:
            self._cache["active_char_id"] = str(char_id)
        self._save()

    def load_char_tab_order(self) -> List[str]:
        """
        读取用户自定义的角色标签顺序。
        如果不存在，返回空列表（表示使用默认排序）。
        """
        order = self.get("char_tab_order")
        if isinstance(order, list):
            return [str(x) for x in order]
        return []

    def save_char_tab_order(self, order: List[str]):
        """
        保存用户自定义的角色标签顺序。
        """
        if not order:
            self._cache.pop("char_tab_order", None)
        else:
            self._cache["char_tab_order"] = [str(x) for x in order]
        self._save()

    def get_paths_to_delete(self, char_id: str) -> List[str]:
        """
        获取删除指定 char_id 时将删除的所有路径（相对路径格式）。
        用于在确认弹窗中展示给用户。
        
        返回的路径列表包含：
        - exported_outfit/{char_id}
        - exported_pack/Character_and_Outfits_{char_id}.*
        - original_body/{char_id}
        - target_body/{char_id}
        - original_outfit/{char_id}
        - char_config/{char_id}.json
        """
        if self.is_workspace(char_id):
            return []
        
        existing_paths: List[str] = []

        path = os.path.join(self.root_dir, "exported_outfit", char_id)
        if os.path.isdir(path):
            existing_paths.append(f"exported_outfit/{char_id}")

        pack_dir = os.path.join(self.root_dir, "exported_pack")
        if os.path.isdir(pack_dir):
            try:
                pattern = f"Character_and_Outfits_{char_id}.*"
                pack_found: List[str] = []
                for name in os.listdir(pack_dir):
                    if name.startswith(f"Character_and_Outfits_{char_id}"):
                        pack_found.append(name)
                if pack_found:
                    existing_paths.append(f"exported_pack/{'+'.join(pack_found)}")
            except Exception:
                pass

        path = os.path.join(self.root_dir, "original_body", char_id)
        if os.path.isdir(path):
            existing_paths.append(f"original_body/{char_id}")

        path = os.path.join(self.root_dir, "target_body", char_id)
        if os.path.isdir(path):
            existing_paths.append(f"target_body/{char_id}")

        path = os.path.join(self.root_dir, "original_outfit", char_id)
        if os.path.isdir(path):
            existing_paths.append(f"original_outfit/{char_id}")

        path = os.path.join(self.root_dir, "char_config", f"{char_id}.json")
        if os.path.isfile(path):
            existing_paths.append(f"char_config/{char_id}.json")

        return existing_paths

    def delete_char_data(self, char_id: str):
        """
        删除与指定 char_id 相关的所有数据目录和文件：
        - exported_outfit/{char_id}
        - exported_pack/Character_and_Outfits_{char_id}.*
        - original_body/{char_id}
        - target_body/{char_id}
        - original_outfit/{char_id}
        - char_config/{char_id}.json
        
        注意：内置 workspace 角色不可删除，调用此方法时无效。
        """
        # 内置 workspace 不可删除
        if self.is_workspace(char_id):
            return
        
        import shutil

        dirs_to_delete = [
            os.path.join(self.root_dir, "exported_outfit", char_id),
            os.path.join(self.root_dir, "original_body", char_id),
            os.path.join(self.root_dir, "target_body", char_id),
            os.path.join(self.root_dir, "original_outfit", char_id),
        ]
        for d in dirs_to_delete:
            if os.path.isdir(d):
                try:
                    shutil.rmtree(d)
                except Exception:
                    pass

        # 删除 exported_pack 中匹配的文件
        pack_dir = os.path.join(self.root_dir, "exported_pack")
        if os.path.isdir(pack_dir):
            pattern = os.path.join(pack_dir, f"Character_and_Outfits_{char_id}.*")
            for f in glob.glob(pattern):
                try:
                    os.remove(f)
                except Exception:
                    pass

        # 删除 char_config 文件
        cfg_path = os.path.join(self.root_dir, "char_config", f"{char_id}.json")
        if os.path.isfile(cfg_path):
            try:
                os.remove(cfg_path)
            except Exception:
                pass


        # 如果当前激活的是被删除的角色，清除激活状态
        if self.load_active_char_id() == char_id:
            self.save_active_char_id("")

    # ---------- 基于 char_id 的动态路径方法 ----------

    def _get_char_id(self, char_id: Optional[str]) -> str:
        """
        获取有效的 char_id，如果未提供则使用 active_char_id。
        """
        if char_id:
            return char_id
        active = self.load_active_char_id()
        if active:
            return active
        # 如果都没有，返回第一个可用的
        available = self.scan_char_ids()
        if available:
            return available[0]
        return ""

    def get_original_outfit_dir(self, char_id: Optional[str] = None) -> str:
        """
        返回 original_outfit/{char_id}/ 的绝对路径。
        """
        cid = self._get_char_id(char_id)
        if not cid:
            return os.path.join(self.root_dir, "original_outfit")
        return os.path.join(self.root_dir, "original_outfit", cid)

    def get_original_body_dir(self, char_id: Optional[str] = None) -> str:
        """
        返回 original_body/{char_id}/ 的绝对路径。
        """
        cid = self._get_char_id(char_id)
        if not cid:
            return os.path.join(self.root_dir, "original_body")
        return os.path.join(self.root_dir, "original_body", cid)

    def get_target_body_dir(self, char_id: Optional[str] = None) -> str:
        """
        返回 target_body/{char_id}/ 的绝对路径。
        """
        cid = self._get_char_id(char_id)
        if not cid:
            return os.path.join(self.root_dir, "target_body")
        return os.path.join(self.root_dir, "target_body", cid)

    def get_exported_outfit_dir(self, char_id: Optional[str] = None) -> str:
        """
        返回 exported_outfit/{char_id}/ 的绝对路径。
        """
        cid = self._get_char_id(char_id)
        if not cid:
            return os.path.join(self.root_dir, "exported_outfit")
        return os.path.join(self.root_dir, "exported_outfit", cid)

    def get_outfit_index_path(self, char_id: Optional[str] = None) -> str:
        """
        返回 exported_outfit/{char_id}/outfit_index.json 的绝对路径。
        """
        return os.path.join(self.get_exported_outfit_dir(char_id), "outfit_index.json")

    def get_exported_pack_dir(self) -> str:
        """
        返回 exported_pack/ 的绝对路径。
        """
        return os.path.join(self.root_dir, "exported_pack")

    def get_char_config_path(self, char_id: str) -> str:
        """
        返回 char_config/{char_id}.json 的绝对路径。
        """
        return os.path.join(self.root_dir, "char_config", f"{char_id}.json")

    def get_available_chars(self) -> List[str]:
        """
        扫描 char_config/ 目录返回所有可用 char_id 列表。
        等同于 scan_char_ids。
        """
        return self.scan_char_ids()

    def ensure_char_dir(self, char_id: Optional[str] = None):
        """
        确保当前 char_id 相关的所有目录都存在。
        """
        cid = self._get_char_id(char_id)
        if cid:
            os.makedirs(self.get_original_outfit_dir(cid), exist_ok=True)
            os.makedirs(self.get_original_body_dir(cid), exist_ok=True)
            os.makedirs(self.get_target_body_dir(cid), exist_ok=True)
            os.makedirs(self.get_exported_outfit_dir(cid), exist_ok=True)
