"""
Body Slider Outfitter - Outfit 索引管理器

职责：
- 在 {output_dir}/outfit_index.json 中维护：
  1) target_body 相对路径 与 output 中对应文件夹路径的映射（一对一）
  2) original_outfit 原始文件与 output 中导出文件的映射（一对多）
  3) 当前程序版本号（来自 core/version.txt）
- 提供：
  - 新增/更新映射
  - 删除映射（对应 Revert to Origin）
  - 校验并修复因外部删除导致的过期条目
"""

import json
import logging
import os
import shutil
from typing import Dict, List, Optional

from .version import get_version as _get_version_from_file

logger = logging.getLogger(__name__)


class OutfitIndexManager:
    """
    管理 outfit_index.json 的加载、写入、更新和校验。
    所有路径在索引内部统一使用相对于 root_dir 的路径。
    """

    INDEX_FILENAME = "outfit_index.json"

    def __init__(self, root_dir: str, output_dir: str):
        """
        :param root_dir: 项目根目录（包含 core/, original_outfit/, exported_outfit/ 等）
        :param output_dir: 导出目录（如 exported_outfit）的绝对路径
        """
        self.root_dir = os.path.abspath(root_dir)
        self.output_dir = os.path.abspath(output_dir)
        self.index_path = os.path.join(self.output_dir, self.INDEX_FILENAME)

        # 内存索引结构
        self.index: Dict = {
            "outfitter_version": "",
            "target_body_folders": {},   # target_body_file_rel -> output_folder_rel
            "outfits": {},               # original_outfit_rel -> [exported_rel, ...]
        }

    # ---------- 加载 / 保存 ----------

    def load(self, rebuild_on_failure: bool = False):
        """
        从 outfit_index.json 加载；若不存在则创建空索引。
        同时写入当前版本号。

        :param rebuild_on_failure: 加载失败时是否尝试从文件系统重建索引。
        """
        self.index = {
            "outfitter_version": "",
            "target_body_folders": {},
            "outfits": {},
        }

        load_failed = False

        if os.path.exists(self.index_path):
            try:
                with open(self.index_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    self.index = data
                else:
                    load_failed = True
            except Exception:
                load_failed = True
        else:
            # 文件不存在，不算失败（首次运行）
            pass

        # 加载失败时尝试从文件系统重建
        if load_failed and rebuild_on_failure:
            logger.warning(
                "outfit_index.json 加载失败，尝试从文件系统重建: %s", self.index_path
            )
            try:
                self.rebuild_from_filesystem()
                return
            except Exception as e:
                logger.error("从文件系统重建索引也失败: %s", e, exc_info=True)

        # 保证必要字段存在
        if "outfitter_version" not in self.index:
            self.index["outfitter_version"] = ""
        if "target_body_folders" not in self.index or not isinstance(self.index["target_body_folders"], dict):
            self.index["target_body_folders"] = {}
        if "outfits" not in self.index or not isinstance(self.index["outfits"], dict):
            self.index["outfits"] = {}

        # 写入当前版本号
        self.ensure_version()

    def save(self):
        """
        将内存索引写回 outfit_index.json。
        写入前先创建 .bak 备份文件，防止索引数据丢失。
        最多保留 1 个备份，避免磁盘占用。
        """
        os.makedirs(os.path.dirname(self.index_path) or ".", exist_ok=True)

        # 创建备份：将现有索引文件复制为 .bak
        bak_path = self.index_path + ".bak"
        if os.path.exists(self.index_path):
            try:
                shutil.copy2(self.index_path, bak_path)
            except Exception as e:
                logger.warning("Failed to backup outfit_index.json: %s", e)

        # 写入新索引
        try:
            with open(self.index_path, "w", encoding="utf-8-sig") as f:
                json.dump(self.index, f, ensure_ascii=False, indent=2)
        except Exception:
            # 写入失败时尝试恢复备份
            if os.path.exists(bak_path):
                try:
                    shutil.copy2(bak_path, self.index_path)
                    logger.error(
                        "Failed to save outfit_index.json, restored from backup"
                    )
                except Exception:
                    pass
            raise

    # ---------- 版本号 ----------

    def get_version(self) -> str:
        """
        返回当前程序版本号（从 core/version.txt）。
        """
        return _get_version_from_file()

    def ensure_version(self):
        """
        确保索引中的 outfitter_version 与当前程序版本号一致。
        """
        current = self.get_version()
        self.index["outfitter_version"] = current

    # ---------- 路径工具 ----------

    def _rel(self, path: str) -> str:
        """
        将绝对路径转为相对于 root_dir 的路径，并统一使用正斜杠；
        如果已经是相对路径或无法相对化，则原样返回。
        """
        if not path:
            return path
        try:
            return self._normalize_path(os.path.relpath(path, self.root_dir))
        except Exception:
            return path

    def _abs(self, rel_path: str) -> str:
        """
        将相对路径（基于 root_dir）转为绝对路径。
        """
        if not rel_path:
            return rel_path
        if os.path.isabs(rel_path):
            return rel_path
        return os.path.join(self.root_dir, rel_path)

    # ---------- target_body 文件夹映射 ----------

    def add_target_body_folder(self, target_body_file_rel: str, output_folder_rel: str):
        """
        添加或更新 target_body 文件夹映射。

        :param target_body_file_rel: target_body 文件相对路径，如 "target_body/aaa/body.pac"
        :param output_folder_rel: 对应输出文件夹相对路径，如 "exported_outfit/aaa/body"
        """
        tb = self.index["target_body_folders"]
        # 统一使用正斜杠，确保与原始角色包路径格式一致
        tb[self._normalize_path(target_body_file_rel)] = self._normalize_path(output_folder_rel)

    def remove_target_body_folder(self, target_body_rel: str):
        """
        删除 target_body 文件夹映射（如果存在）。
        """
        self.index["target_body_folders"].pop(target_body_rel, None)

    def get_output_folder_for_target(self, target_body_rel: str) -> Optional[str]:
        """
        查询某 target_body 对应的输出文件夹相对路径。
        兼容正斜杠和反斜杠两种格式。
        """
        tb = self.index["target_body_folders"]
        # 先尝试原样匹配
        if target_body_rel in tb:
            return tb[target_body_rel]
        # 尝试规范化后匹配（兼容 \\ 和 /）
        normalized = self._normalize_path(target_body_rel)
        if normalized in tb:
            return tb[normalized]
        # 最后尝试对索引中所有 key 做规范化匹配（兜底）
        for key, value in tb.items():
            if self._normalize_path(key) == normalized:
                return value
        return None

    # ---------- outfit 文件映射 ----------

    def add_outfit_file(self, original_outfit_rel: str, exported_file_rel: str):
        """
        添加 outfit 导出文件映射（一对多）。

        :param original_outfit_rel: original_outfit 中文件的相对路径
        :param exported_file_rel: 导出文件的相对路径
        """
        outfits = self.index["outfits"]
        original_outfit_rel = self._normalize_path(original_outfit_rel)
        exported_file_rel = self._normalize_path(exported_file_rel)

        if original_outfit_rel not in outfits:
            outfits[original_outfit_rel] = []
        lst = outfits[original_outfit_rel]
        if exported_file_rel not in lst:
            lst.append(exported_file_rel)

    def remove_outfit_file(self, original_outfit_rel: str, exported_file_rel: str):
        """
        移除 outfit 导出文件映射中的某一条。
        如果列表为空，则删除该 key。
        """
        outfits = self.index["outfits"]
        original_outfit_rel = self._normalize_path(original_outfit_rel)
        exported_file_rel = self._normalize_path(exported_file_rel)

        if original_outfit_rel not in outfits:
            return
        lst = outfits[original_outfit_rel]
        if exported_file_rel in lst:
            lst.remove(exported_file_rel)
        if not lst:
            outfits.pop(original_outfit_rel, None)

    def get_exported_files(self, original_outfit_rel: str) -> List[str]:
        """
        返回某 outfit 的所有导出文件相对路径。
        """
        original_outfit_rel = self._normalize_path(original_outfit_rel)
        return list(self.index["outfits"].get(original_outfit_rel, []))

    # ---------- 路径规范化 ----------

    @staticmethod
    def _normalize_path(p: str) -> str:
        """
        规范化路径用于比较和存储：
        - 统一使用正斜杠
        不改变原始语义，仅用于一致化。
        """
        if not p:
            return p
        return p.replace("\\", "/")

    # ---------- 校验与清理（外部删除兜底） ----------

    def validate_and_clean(self):
        """
        校验索引中记录的文件是否真实存在，
        移除因外部删除或手动修改导致的过期条目。
        """
        # 清理 outfits 中不存在的导出文件
        outfits = self.index["outfits"]
        empty_keys = []
        for orig_rel, paths in list(outfits.items()):
            valid = []
            for p in paths:
                abs_p = self._abs(p)
                if os.path.isfile(abs_p):
                    valid.append(p)
                else:
                    try:
                        rel_from_output = os.path.relpath(abs_p, self.output_dir)
                        candidate = os.path.normpath(os.path.join(self.output_dir, rel_from_output))
                        if os.path.isfile(candidate) and candidate != abs_p:
                            new_rel = self._rel(candidate)
                            valid.append(new_rel)
                    except Exception:
                        pass
            if valid:
                outfits[orig_rel] = valid
            else:
                empty_keys.append(orig_rel)
        for k in empty_keys:
            outfits.pop(k, None)

        # 清理 target_body_folders 中不存在的输出目录
        tb = self.index["target_body_folders"]
        remove_tb = []
        for target_rel, out_rel in tb.items():
            abs_dir = self._abs(out_rel)
            if os.path.isdir(abs_dir):
                continue
            try:
                rel_from_output = os.path.relpath(abs_dir, self.output_dir)
                candidate = os.path.normpath(os.path.join(self.output_dir, rel_from_output))
                if os.path.isdir(candidate):
                    tb[target_rel] = self._rel(candidate)
                else:
                    remove_tb.append(target_rel)
            except Exception:
                remove_tb.append(target_rel)
        for k in remove_tb:
            tb.pop(k, None)

    # ---------- 从文件系统重建索引 ----------

    def _infer_char_id(self) -> str:
        """
        从 output_dir 推断 char_id。

        新路径逻辑下，output_dir = root_dir/exported_outfit/{char_id}/
        因此 output_dir 的父目录名就是 "exported_outfit"，output_dir 自身名就是 char_id。

        例如:
          output_dir = "D:/.../exported_outfit/damiane/"
          -> char_id = "damiane"

        如果无法推断，返回空字符串。
        """
        try:
            # output_dir 本身可能就是 {char_id}
            parent = os.path.basename(os.path.normpath(self.output_dir))
            grandparent = os.path.basename(os.path.dirname(os.path.normpath(self.output_dir)))

            # 如果父目录名是 "exported_outfit"，则 output_dir 就是 char_id 目录
            if grandparent == "exported_outfit":
                return parent

            # 否则尝试从 root_dir 推断
            # output_dir 相对于 root_dir 的相对路径应为 exported_outfit/{char_id}
            rel = os.path.relpath(self.output_dir, self.root_dir)
            parts = rel.replace("\\", "/").split("/")
            # 期望: ["exported_outfit", "char_id"]
            if len(parts) >= 2 and parts[0] == "exported_outfit":
                return parts[1]
        except Exception:
            pass
        return ""

    def _get_target_body_dir_for_char(self, char_id: str) -> str:
        """
        返回 target_body/{char_id}/ 的绝对路径。
        """
        return os.path.join(self.root_dir, "target_body", char_id)

    def _get_original_outfit_dir_for_char(self, char_id: str) -> str:
        """
        返回 original_outfit/{char_id}/ 的绝对路径。
        """
        return os.path.join(self.root_dir, "original_outfit", char_id)

    def rebuild_from_filesystem(self):
        """
        根据 exported_outfit/{char_id}/ 目录中的实际文件结构重建索引。
        严格基于文件系统状态：文件不存在就删除对应条目。

        调用场景：
        - 索引加载失败时的自动恢复
        - 用户刷新 outfit 文件树时的索引同步

        新路径逻辑：
          output_dir = root_dir/exported_outfit/{char_id}/
          target_body_dir = root_dir/target_body/{char_id}/
          original_outfit_dir = root_dir/original_outfit/{char_id}/

        导出文件路径格式（相对于 root_dir）:
          exported_outfit/{char_id}/{target_body_rel_no_ext}/{outfit_rel}

        索引中存储的格式（与 orchestrator 保持一致）:
          - original_outfit_rel: 相对于 original_outfit/{char_id}/ 的纯相对路径
          - exported_file_rel: 相对于 root_dir 的路径
          - target_body_file_rel: 相对于 root_dir 的路径
          - output_folder_rel: 相对于 root_dir 的路径

        返回: (old_tb, old_outfits) 重建前的 target_body_folders 和 outfits 副本，
              供调用方在需要时回滚。
        """
        # 保存当前索引副本，用于回滚
        old_tb = dict(self.index.get("target_body_folders", {}))
        old_outfits = {k: list(v) for k, v in self.index.get("outfits", {}).items()}

        new_tb = {}
        new_outfits = {}

        # 推断 char_id
        char_id = self._infer_char_id()
        if not char_id:
            logger.warning("无法从 output_dir 推断 char_id，重建索引失败: %s", self.output_dir)
            self.index["target_body_folders"] = new_tb
            self.index["outfits"] = new_outfits
            self.ensure_version()
            return old_tb, old_outfits

        if not os.path.isdir(self.output_dir):
            self.index["target_body_folders"] = new_tb
            self.index["outfits"] = new_outfits
            self.ensure_version()
            return old_tb, old_outfits

        target_body_dir = self._get_target_body_dir_for_char(char_id)
        original_outfit_dir = self._get_original_outfit_dir_for_char(char_id)

        # 1) 扫描 target_body/{char_id}/ 下的真实 mesh 文件，建立
        #    "输出文件夹前缀(相对 output_dir)" -> "target_body 文件(相对 root_dir)"
        #    的映射。前缀即 target_body 文件相对于 target_body_dir 去掉扩展名后的路径，
        #    与 orchestrator.get_target_body_folder() 生成的输出目录完全一致，
        #    因此能够正确处理任意嵌套（如 custom/<slider>/<body>）。
        #
        #    prefix_rel: 相对于 output_dir 的前缀（用正斜杠），与该文件在
        #    exported_outfit/{char_id}/ 下作为子目录的前缀同义。
        prefix_to_tb: Dict[str, str] = {}
        try:
            if os.path.isdir(target_body_dir):
                for troot, _, tfiles in os.walk(target_body_dir):
                    for tfname in tfiles:
                        if not tfname.lower().endswith((".obj", ".pac")):
                            continue
                        tb_file_abs = os.path.join(troot, tfname)
                        rel_to_tb_dir = os.path.relpath(tb_file_abs, target_body_dir)
                        folder_no_ext, _ = os.path.splitext(rel_to_tb_dir)
                        prefix_rel = self._normalize_path(folder_no_ext)
                        if not prefix_rel:
                            continue
                        tb_file_rel = self._normalize_path(
                            os.path.relpath(tb_file_abs, self.root_dir)
                        )
                        # 同一前缀若存在 .obj 与 .pac，优先 .obj（与 outfits 同策略）
                        if prefix_rel in prefix_to_tb:
                            if tb_file_abs.lower().endswith(".obj") and not prefix_to_tb[prefix_rel].lower().endswith(".obj"):
                                prefix_to_tb[prefix_rel] = tb_file_rel
                        else:
                            prefix_to_tb[prefix_rel] = tb_file_rel
        except Exception as e:
            logger.error("Error scanning target body mesh files: %s", e, exc_info=True)

        # 按前缀长度降序排列，确保最长（最深）前缀优先匹配，避免短前缀误吞
        sorted_prefixes = sorted(prefix_to_tb.keys(), key=len, reverse=True)

        # 据此填充 target_body_folders：output_folder_rel = exported_outfit/{char_id}/{prefix}
        for prefix_rel in sorted_prefixes:
            output_folder_abs = os.path.join(self.output_dir, prefix_rel)
            if os.path.isdir(output_folder_abs):
                output_folder_rel = self._normalize_path(
                    os.path.relpath(output_folder_abs, self.root_dir)
                )
                new_tb[prefix_to_tb[prefix_rel]] = output_folder_rel

        # 2) 扫描所有 .obj/.pac 文件，重建 outfits 映射
        #    当存在同名的 .obj 和 .pac 时，删除 .pac 保留 .obj（索引中只记录 .obj）
        try:
            for root, dirs, files in os.walk(self.output_dir):
                # 收集该目录下的所有 .obj 和 .pac 文件
                outfit_files = []
                for fname in files:
                    if not fname.lower().endswith((".obj", ".pac")):
                        continue
                    if fname.lower() == self.INDEX_FILENAME.lower():
                        continue
                    outfit_files.append(fname)

                # 检测同名文件：如果存在同名 .obj 和 .pac，删除 .pac
                seen_bases: Dict[str, str] = {}  # base_name -> 保留的文件名
                files_to_remove: set = set()
                for fname in outfit_files:
                    base_name = os.path.splitext(fname)[0]
                    ext = os.path.splitext(fname)[1].lower()
                    if base_name in seen_bases:
                        # 已经有一个文件使用了这个基础名
                        existing_ext = os.path.splitext(seen_bases[base_name])[1].lower()
                        if ext == ".pac" and existing_ext == ".obj":
                            # .obj 优先，删除 .pac
                            files_to_remove.add(fname)
                        elif ext == ".obj" and existing_ext == ".pac":
                            # 新发现 .obj，删除旧的 .pac
                            files_to_remove.add(seen_bases[base_name])
                            seen_bases[base_name] = fname
                        else:
                            # 相同扩展名或其他情况，保留两者
                            pass
                    else:
                        seen_bases[base_name] = fname

                # 执行删除操作
                for fname in files_to_remove:
                    try:
                        pac_path = os.path.join(root, fname)
                        os.remove(pac_path)
                        logger.info("删除同名 .pac 文件（保留 .obj）: %s", pac_path)
                    except Exception as e:
                        logger.warning("删除同名 .pac 文件失败: %s, 错误: %s", fname, e)

                # 处理保留的文件
                for fname in outfit_files:
                    if fname in files_to_remove:
                        continue

                    fpath = os.path.join(root, fname)
                    rel_from_output = os.path.relpath(fpath, self.output_dir)
                    rel_norm = self._normalize_path(rel_from_output)  # 用正斜杠
                    rel_parts = rel_norm.split("/")

                    # 用 target_body 前缀精确剥离 target body 文件夹段，
                    # 得到 outfit 自身相对路径（与导出时 outfit_rel 一致）。
                    outfit_rel = None
                    matched_prefix = None
                    for prefix_rel in sorted_prefixes:
                        # 前缀必须作为完整目录段匹配（前缀 + "/"），
                        # 避免短前缀误匹配更深路径里同名片段。
                        if rel_norm == prefix_rel or rel_norm.startswith(prefix_rel + "/"):
                            tail = rel_norm[len(prefix_rel) + 1:] if len(rel_norm) > len(prefix_rel) else ""
                            outfit_rel = self._normalize_path(tail)
                            matched_prefix = prefix_rel
                            break

                    # 兜底：找不到任何 target_body 前缀（例如 target body 文件已外部删除，
                    # 但 exported_outfit 中残留导出文件）。退化为仅丢弃首段，
                    # 与旧逻辑保持兼容，尽量不丢数据。
                    if outfit_rel is None:
                        if len(rel_parts) < 2:
                            outfit_rel = self._normalize_path(rel_parts[0]) if rel_parts else ""
                        else:
                            outfit_rel = self._normalize_path("/".join(rel_parts[1:]))

                    # 验证 original_outfit 中存在对应文件（不考虑扩展名），不存在则跳过
                    # exported 文件可能是 .obj，但 original 文件可能是 .pac
                    orig_base, _ = os.path.splitext(outfit_rel)
                    orig_found = False
                    original_outfit_rel = None
                    for orig_ext in (".pac", ".obj"):
                        candidate_rel = orig_base + orig_ext
                        orig_candidate = os.path.join(original_outfit_dir, candidate_rel)
                        if os.path.isfile(orig_candidate):
                            orig_found = True
                            # 使用实际找到的 original 文件路径作为索引键
                            original_outfit_rel = self._normalize_path(candidate_rel)
                            break
                    if not orig_found:
                        continue

                    exported_rel = self._normalize_path(os.path.relpath(fpath, self.root_dir))

                    if original_outfit_rel not in new_outfits:
                        new_outfits[original_outfit_rel] = []
                    if exported_rel not in new_outfits[original_outfit_rel]:
                        new_outfits[original_outfit_rel].append(exported_rel)
        except Exception as e:
            logger.error("Error scanning outfits: %s", e, exc_info=True)

        self.index["target_body_folders"] = new_tb
        self.index["outfits"] = new_outfits
        self.ensure_version()
        return old_tb, old_outfits

    def rebuild_and_merge(self):
        """
        从文件系统扫描并同步索引。
        严格基于文件系统状态：文件不存在就删除对应条目。

        调用场景：用户刷新 outfit 文件树前调用，确保索引与文件系统一致。

        返回: (old_tb, old_outfits) 同步前的副本，供调用方在需要时回滚。
        """
        return self.rebuild_from_filesystem()
