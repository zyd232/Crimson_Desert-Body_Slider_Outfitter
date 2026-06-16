"""
Body Slider Outfitter - 角色管理器

职责：
- 管理角色标签的生命周期
- 扫描 char_config/ 目录获取可用角色列表
- 读取角色配置（名称等）
- 注册/注销角色
- 管理角色排序
- 删除角色时清理所有关联文件和目录
- 与 config_manager 协作持久化角色状态
"""

import os
import logging
from typing import List, Optional, Dict

from .config_manager import ConfigManager

logger = logging.getLogger(__name__)


class CharacterManager:
    """
    角色生命周期管理器。
    所有角色相关的操作都通过此类进行，
    确保配置与文件系统的一致性。
    """

    def __init__(self, resource_dir: str, config: ConfigManager):
        """
        初始化角色管理器。

        Args:
            resource_dir: 项目根目录路径。
            config: ConfigManager 实例，用于读写配置。
        """
        self.resource_dir = resource_dir
        self.config = config

    @staticmethod
    def is_workspace(char_id: str) -> bool:
        """
        判断给定的 char_id 是否为内置的 workspace 默认角色。
        """
        return ConfigManager.is_workspace(char_id)

    def ensure_default_character(self):
        """
        确保至少有一个默认角色存在。
        内置 workspace 角色始终存在，如果没有任何其他角色，
        则激活 workspace 作为默认角色。
        """
        active = self.get_active_char_id()
        if not active:
            # 优先激活 workspace
            self.set_active_char_id(ConfigManager.DEFAULT_WORKSPACE_ID)
            return

        # 验证当前激活的角色是否有效
        available = self.get_available_chars()
        if active not in available:
            self.set_active_char_id(ConfigManager.DEFAULT_WORKSPACE_ID)

    def get_active_char_id(self) -> str:
        """获取当前活动角色ID"""
        return self.config.load_active_char_id() or ""

    def set_active_char_id(self, char_id: str):
        """设置当前活动角色ID"""
        self.config.save_active_char_id(char_id)

    def get_characters_dict(self) -> Dict[str, dict]:
        """
        获取角色字典 {char_id: {"display_name": str, ...}}
        
        Returns:
            角色ID到角色信息字典的映射，格式与 CharacterTabBar.set_characters() 兼容
        """
        characters = {}
        for char_id in self.get_char_order():
            display_name = self.get_char_name(char_id)
            characters[char_id] = {"display_name": display_name}
        return characters

    def get_char_name(self, char_id: str) -> str:
        """获取角色显示名称"""
        return self.config.get_char_name(char_id)

    def get_available_chars(self) -> List[str]:
        """扫描 char_config/ 目录返回所有可用 char_id 列表（包含 workspace）"""
        return self.config.scan_char_ids()

    def get_char_order(self) -> List[str]:
        """
        获取角色标签的显示顺序。
        如果用户设置了自定义顺序则使用自定义顺序，
        否则按扫描结果的默认排序。

        Returns:
            char_id 列表，按显示顺序排列。
        """
        order = self.config.load_char_tab_order()
        available = self.get_available_chars()

        if not order:
            return available

        # 过滤掉不存在的 char_id，保持自定义顺序
        valid_order = [cid for cid in order if cid in available]
        # 添加新出现的 char_id 到末尾
        new_chars = [cid for cid in available if cid not in valid_order]
        return valid_order + new_chars

    def set_char_order(self, order: List[str]):
        """
        保存用户自定义的角色标签顺序。

        Args:
            order: 按显示顺序排列的 char_id 列表。
        """
        self.config.save_char_tab_order(order)

    def register_char(self, char_id: str) -> bool:
        """
        注册一个新角色。
        检查 char_config/{char_id}.json 是否存在，
        并将角色添加到配置中。

        Args:
            char_id: 要注册的角色ID。

        Returns:
            True 如果注册成功，False 如果角色配置不存在。
        """
        # workspace 不需要注册
        if self.is_workspace(char_id):
            return True

        # 验证配置文件存在
        if not self.config.load_char_config(char_id):
            return False

        # 确保角色在顺序列表中
        order = self.get_char_order()
        if char_id not in order:
            order.append(char_id)
            self.set_char_order(order)

        # 确保角色目录存在
        self.config.ensure_char_dir(char_id)

        return True

    def unregister_char(self, char_id: str):
        """
        从配置中移除角色，并清理所有关联文件。
        workspace 不能被注销。

        Args:
            char_id: 要注销的角色ID。
        """
        # workspace 不可注销
        if self.is_workspace(char_id):
            return

        # 删除所有关联文件
        self.config.delete_char_data(char_id)

        # 从顺序列表中移除
        order = self.get_char_order()
        if char_id in order:
            order.remove(char_id)
            self.set_char_order(order)

    def delete_character(self, char_id: str) -> Optional[str]:
        """
        删除角色，返回删除后的新活动角色ID。
        workspace 不能被删除，返回 None 表示删除失败。
        
        Args:
            char_id: 要删除的角色ID。
            
        Returns:
            删除后的新活动角色ID，如果删除的是 workspace 则返回 None。
        """
        # workspace 不可删除
        if self.is_workspace(char_id):
            return None

        current_active = self.config.load_active_char_id()
        
        # 删除所有关联文件
        self.config.delete_char_data(char_id)

        # 从顺序列表中移除
        order = self.get_char_order()
        if char_id in order:
            order.remove(char_id)
            self.set_char_order(order)

        # 如果删除的是当前活动角色，切换到第一个可用角色
        if current_active == char_id:
            available = self.get_available_chars()
            if available:
                new_active = available[0]
                self.set_active_char_id(new_active)
                return new_active
            else:
                self.set_active_char_id("")
                return ""
        
        return current_active

    def get_char_info(self, char_id: str) -> dict:
        """
        获取角色的完整信息。

        Args:
            char_id: 角色ID。

        Returns:
            包含角色信息的字典：
            - id: char_id
            - name: 显示名称
            - config: 原始配置内容（workspace 返回空 dict）
        """
        return {
            "id": char_id,
            "name": self.get_char_name(char_id),
            "config": self.config.load_char_config(char_id) if not self.is_workspace(char_id) else {},
        }