"""
Конфигурационный модуль для системы обработки изображений
"""
import yaml
import os
import logging
from pathlib import Path
from typing import Dict, Any, Optional
import copy

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    'google_sheets': {
        'enabled': True,
        'credentials_path': 'config/google_credentials.json',
        'spreadsheet_id': '',
        'worksheet_name': 'Products',
        'check_interval_seconds': 30
    },
    'image_processing': {
        'target_width': 1920,
        'target_height': 1080,
        'quality_improvement': {
            'sharpness': 1.5,
            'contrast': 1.1,
            'saturation': 1.0,
            'brightness': 1.0,
            'denoise_strength': 0.3
        }
    },
    'virtual_frames': {
        'type_1': {
            'margin_top': 15,
            'margin_bottom': 15,
            'margin_left': 15,
            'margin_right': 15,
            'scale_mode': 'fit'
        },
        'type_2': {
            'margin_top': 10,
            'margin_bottom': 10,
            'margin_left': 10,
            'margin_right': 10,
            'scale_mode': 'fit'
        },
        'type_3': {
            'margin_top': 5,
            'margin_bottom': 5,
            'margin_left': 5,
            'margin_right': 5,
            'scale_mode': 'macro'
        }
    },
    'background': {
        'replacement_enabled': True,
        'similarity_threshold': 0.85,
        'reference_backgrounds': {
            'type_1': 'config/backgrounds/type1_reference.png',
            'type_2': 'config/backgrounds/type2_reference.png',
            'type_3': 'config/backgrounds/type3_reference.png'
        }
    },
    'ai_agents': {
        'monitor': {
            'enabled': True,
            'polling_interval': 30
        },
        'processor': {
            'enabled': True,
            'batch_size': 5,
            'max_retries': 2
        },
        'quality_checker': {
            'enabled': True,
            'min_quality_score': 0.8,
            'auto_approve_threshold': 0.95
        }
    },
    'output': {
        'format': 'jpeg',
        'quality': 95,
        'directory': 'output/processed',
        'naming_pattern': '{product_name}_{type_index}{suffix}'
    },
    'logging': {
        'level': 'INFO',
        'file': 'logs/app.log',
        'save_manual_changes': True,
        'save_for_training': True
    },
    'web_interface': {
        'host': '0.0.0.0',
        'port': 5000,
        'preview_width': 640,
        'preview_height': 480
    }
}


class ConfigManager:
    """Менеджер конфигурации с поддержкой горячей перезагрузки"""
    
    def __init__(self, config_path: str = 'config/config.yaml'):
        self.config_path = Path(config_path)
        self.config: Dict[str, Any] = {}
        self.original_config: Dict[str, Any] = {}
        self.load_config()
        
    def load_config(self) -> Dict[str, Any]:
        """Загрузка конфигурации из файла"""
        if self.config_path.exists():
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    self.config = yaml.safe_load(f) or {}
                self.original_config = copy.deepcopy(self.config)
                logger.info(f"Конфигурация загружена из {self.config_path}")
            except Exception as e:
                logger.error(f"Ошибка загрузки конфигурации: {e}")
                self.config = copy.deepcopy(DEFAULT_CONFIG)
        else:
            self.config = copy.deepcopy(DEFAULT_CONFIG)
            self.save_config()
            logger.info("Создана конфигурация по умолчанию")
        
        return self.config
    
    def save_config(self) -> bool:
        """Сохранение конфигурации в файл"""
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.config_path, 'w', encoding='utf-8') as f:
                yaml.dump(self.config, f, allow_unicode=True, default_flow_style=False)
            logger.info(f"Конфигурация сохранена в {self.config_path}")
            return True
        except Exception as e:
            logger.error(f"Ошибка сохранения конфигурации: {e}")
            return False
    
    def reset_to_defaults(self) -> bool:
        """Сброс к настройкам по умолчанию"""
        self.config = copy.deepcopy(DEFAULT_CONFIG)
        return self.save_config()
    
    def get(self, key: str, default: Any = None) -> Any:
        """Получение значения конфигурации по ключу (точечная нотация)"""
        keys = key.split('.')
        value = self.config
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value
    
    def set(self, key: str, value: Any) -> bool:
        """Установка значения конфигурации по ключу (точечная нотация)"""
        keys = key.split('.')
        config = self.config
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        config[keys[-1]] = value
        return self.save_config()
    
    def update_virtual_frame(self, frame_type: str, margins: Dict[str, float]) -> bool:
        """Обновление виртуальных рамок для типа кадра"""
        if frame_type not in self.config.get('virtual_frames', {}):
            return False
        
        self.config['virtual_frames'][frame_type].update(margins)
        return self.save_config()
    
    def update_quality_settings(self, settings: Dict[str, float]) -> bool:
        """Обновление настроек качества изображения"""
        if 'quality_improvement' not in self.config.get('image_processing', {}):
            return False
        
        self.config['image_processing']['quality_improvement'].update(settings)
        return self.save_config()
    
    def get_virtual_frame(self, frame_type: str) -> Optional[Dict[str, Any]]:
        """Получение настроек виртуальных рамок для типа кадра"""
        return self.config.get('virtual_frames', {}).get(frame_type)
    
    def get_quality_settings(self) -> Dict[str, float]:
        """Получение настроек улучшения качества"""
        return self.config.get('image_processing', {}).get('quality_improvement', {})


# Глобальный экземпляр менеджера конфигурации
config_manager = ConfigManager()
