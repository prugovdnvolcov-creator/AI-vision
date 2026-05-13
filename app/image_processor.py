"""
Модуль обработки изображений с использованием ИИ
"""
import cv2
import numpy as np
from PIL import Image, ImageEnhance
from pathlib import Path
from typing import Tuple, Optional, Dict, Any
import logging
from rembg import remove
from skimage.metrics import structural_similarity as ssim
import torch
import torchvision.transforms as transforms

logger = logging.getLogger(__name__)


class ImageProcessor:
    """Основной класс для обработки изображений"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.target_width = config.get('target_width', 1920)
        self.target_height = config.get('target_height', 1080)
        self.quality_settings = config.get('quality_improvement', {})
        self.virtual_frames = config.get('virtual_frames', {})
        self.background_config = config.get('background', {})
        
    def load_image(self, image_path: str) -> np.ndarray:
        """Загрузка изображения"""
        image = cv2.imread(str(image_path))
        if image is None:
            raise ValueError(f"Не удалось загрузить изображение: {image_path}")
        return image
    
    def save_image(self, image: np.ndarray, output_path: str, quality: int = 95):
        """Сохранение изображения"""
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(output_path), image, [cv2.IMWRITE_JPEG_QUALITY, quality])
        logger.info(f"Изображение сохранено: {output_path}")
    
    def resize_to_target(self, image: np.ndarray) -> np.ndarray:
        """Изменение размера изображения до целевого (1920x1080)"""
        height, width = image.shape[:2]
        
        if width == self.target_width and height == self.target_height:
            return image
        
        # Сохраняем пропорции при масштабировании
        scale = min(self.target_width / width, self.target_height / height)
        new_width = int(width * scale)
        new_height = int(height * scale)
        
        resized = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_LANCZOS4)
        
        # Добавляем черные поля если необходимо
        result = np.zeros((self.target_height, self.target_width, 3), dtype=np.uint8)
        y_offset = (self.target_height - new_height) // 2
        x_offset = (self.target_width - new_width) // 2
        result[y_offset:y_offset + new_height, x_offset:x_offset + new_width] = resized
        
        return result
    
    def enhance_quality(self, image: np.ndarray, settings: Optional[Dict[str, float]] = None) -> np.ndarray:
        """Улучшение качества изображения (резкость, цветокоррекция)"""
        if settings is None:
            settings = self.quality_settings
        
        # Конвертируем в PIL для удобной работы с цветами
        image_pil = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        
        # Применяем улучшения
        if settings.get('sharpness', 1.0) != 1.0:
            enhancer = ImageEnhance.Sharpness(image_pil)
            image_pil = enhancer.enhance(settings['sharpness'])
        
        if settings.get('contrast', 1.0) != 1.0:
            enhancer = ImageEnhance.Contrast(image_pil)
            image_pil = enhancer.enhance(settings['contrast'])
        
        if settings.get('saturation', 1.0) != 1.0:
            enhancer = ImageEnhance.Color(image_pil)
            image_pil = enhancer.enhance(settings['saturation'])
        
        if settings.get('brightness', 1.0) != 1.0:
            enhancer = ImageEnhance.Brightness(image_pil)
            image_pil = enhancer.enhance(settings['brightness'])
        
        # Конвертируем обратно в OpenCV формат
        image = cv2.cvtColor(np.array(image_pil), cv2.COLOR_RGB2BGR)
        
        # Применяем шумоподавление если указано
        denoise_strength = settings.get('denoise_strength', 0)
        if denoise_strength > 0:
            image = cv2.fastNlMeansDenoisingColored(image, None, 
                                                     h=int(denoise_strength * 10),
                                                     hColor=int(denoise_strength * 10))
        
        return image
    
    def remove_background(self, image: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Удаление фона с изображения"""
        # Конвертируем в PIL для rembg
        image_pil = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        
        # Удаляем фон
        result = remove(image_pil)
        
        # Конвертируем обратно в numpy array
        result_np = np.array(result)
        
        # Если есть альфа-канал, создаем маску
        if result_np.shape[2] == 4:
            mask = result_np[:, :, 3]
            rgb = result_np[:, :, :3]
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), mask
        else:
            return cv2.cvtColor(result_np, cv2.COLOR_RGB2BGR), None
    
    def compare_backgrounds(self, image1: np.ndarray, image2: np.ndarray) -> float:
        """Сравнение двух фонов на схожесть"""
        # Уменьшаем изображения для быстрого сравнения
        img1_resized = cv2.resize(image1, (256, 256))
        img2_resized = cv2.resize(image2, (256, 256))
        
        # Конвертируем в оттенки серого
        img1_gray = cv2.cvtColor(img1_resized, cv2.COLOR_BGR2GRAY)
        img2_gray = cv2.cvtColor(img2_resized, cv2.COLOR_BGR2GRAY)
        
        # Вычисляем SSIM
        score, _ = ssim(img1_gray, img2_gray, full=True)
        return score
    
    def replace_background(self, image: np.ndarray, foreground_mask: np.ndarray, 
                          reference_bg: str) -> np.ndarray:
        """Замена фона на эталонный"""
        # Загружаем эталонный фон
        bg_image = cv2.imread(reference_bg)
        if bg_image is None:
            logger.warning(f"Не удалось загрузить эталонный фон: {reference_bg}")
            return image
        
        # Изменяем размер фона под целевой
        bg_image = cv2.resize(bg_image, (self.target_width, self.target_height))
        
        # Создаем маску из альфа-канала
        if foreground_mask is not None:
            mask = cv2.threshold(foreground_mask, 127, 255, cv2.THRESH_BINARY)[1]
            mask_3ch = cv2.merge([mask, mask, mask])
            
            # Инвертируем маску для фона
            mask_inv = cv2.bitwise_not(mask_3ch)
            
            # Вырезаем объект
            fg = cv2.bitwise_and(image, image, mask=mask_3ch)
            
            # Вырезаем фон
            bg = cv2.bitwise_and(bg_image, bg_image, mask=mask_inv)
            
            # Комбинируем
            result = cv2.add(fg, bg)
            return result
        
        return image
    
    def detect_main_object(self, image: np.ndarray, mask: Optional[np.ndarray] = None) -> Dict[str, Any]:
        """Обнаружение главного объекта и его границ"""
        if mask is None:
            # Если маски нет, пытаемся обнаружить объект через детекцию краев
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        else:
            # Используем предоставленную маску
            _, binary = cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)
            contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        # Находим наибольший контур (предполагаем, что это главный объект)
        if contours:
            largest_contour = max(contours, key=cv2.contourArea)
            x, y, w, h = cv2.boundingRect(largest_contour)
            return {
                'x': x,
                'y': y,
                'width': w,
                'height': h,
                'contour': largest_contour,
                'area': cv2.contourArea(largest_contour)
            }
        
        # Если ничего не найдено, возвращаем полное изображение
        height, width = image.shape[:2]
        return {
            'x': 0,
            'y': 0,
            'width': width,
            'height': height,
            'contour': None,
            'area': width * height
        }
    
    def scale_object_to_virtual_frame(self, image: np.ndarray, object_bounds: Dict[str, Any],
                                      virtual_frame: Dict[str, float], 
                                      scale_mode: str = 'fit') -> np.ndarray:
        """
        Масштабирование главного объекта к виртуальным рамкам
        
        Args:
            image: Исходное изображение
            object_bounds: Границы объекта
            virtual_frame: Параметры виртуальных рамок (margin_top, margin_bottom, etc.)
            scale_mode: Режим масштабирования ('fit', 'fill', 'macro')
        """
        height, width = image.shape[:2]
        obj_x, obj_y, obj_w, obj_h = object_bounds['x'], object_bounds['y'], \
                                      object_bounds['width'], object_bounds['height']
        
        # Вычисляем размеры виртуальной рамки в пикселях
        margin_top = int(height * virtual_frame.get('margin_top', 10) / 100)
        margin_bottom = int(height * virtual_frame.get('margin_bottom', 10) / 100)
        margin_left = int(width * virtual_frame.get('margin_left', 10) / 100)
        margin_right = int(width * virtual_frame.get('margin_right', 10) / 100)
        
        frame_x = margin_left
        frame_y = margin_top
        frame_w = width - margin_left - margin_right
        frame_h = height - margin_top - margin_bottom
        
        # Вырезаем объект
        obj_roi = image[obj_y:obj_y + obj_h, obj_x:obj_x + obj_w]
        
        if scale_mode == 'macro':
            # Для макросъемки масштабируем объект крупно, игнорируя строгие рамки
            scale_factor = min(frame_w / obj_w * 1.2, frame_h / obj_h * 1.2)
        elif scale_mode == 'fill':
            scale_factor = max(frame_w / obj_w, frame_h / obj_h)
        else:  # fit
            scale_factor = min(frame_w / obj_w, frame_h / obj_h)
        
        # Масштабируем объект
        new_obj_w = int(obj_w * scale_factor)
        new_obj_h = int(obj_h * scale_factor)
        scaled_obj = cv2.resize(obj_roi, (new_obj_w, new_obj_h), interpolation=cv2.INTER_LANCZOS4)
        
        # Создаем новое изображение с фоном
        result = np.zeros_like(image)
        
        # Вычисляем позицию для центрирования
        center_x = width // 2
        center_y = height // 2
        paste_x = center_x - new_obj_w // 2
        paste_y = center_y - new_obj_h // 2
        
        # Вставляем масштабированный объект
        result[paste_y:paste_y + new_obj_h, paste_x:paste_x + new_obj_w] = scaled_obj
        
        return result
    
    def correct_orientation(self, image: np.ndarray) -> np.ndarray:
        """Коррекция ориентации (выравнивание по вертикали/горизонтали)"""
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150)
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=100, 
                                minLineLength=100, maxLineGap=10)
        
        if lines is not None and len(lines) > 0:
            # Вычисляем средний угол наклона
            angles = []
            for line in lines:
                x1, y1, x2, y2 = line[0]
                angle = np.arctan2(y2 - y1, x2 - x1) * 180 / np.pi
                if abs(angle) < 45:  # Учитываем только близкие к горизонтали
                    angles.append(angle)
            
            if angles:
                avg_angle = np.median(angles)
                if abs(avg_angle) > 0.5:  # Если отклонение значительное
                    # Поворачиваем изображение
                    image_center = tuple(np.array(image.shape[1::-1]) / 2.0)
                    rot_mat = cv2.getRotationMatrix2D(image_center, -avg_angle, 1.0)
                    image = cv2.warpAffine(image, rot_mat, image.shape[1::-1], 
                                          flags=cv2.INTER_LINEAR, 
                                          borderMode=cv2.BORDER_REPLICATE)
        
        return image
    
    def process_image(self, image_path: str, output_path: str, 
                     frame_type: str = 'type_1',
                     custom_margins: Optional[Dict[str, float]] = None,
                     custom_quality: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
        """
        Полный цикл обработки изображения
        
        Returns:
            Dict с результатами обработки
        """
        result = {
            'success': False,
            'output_path': None,
            'metrics': {},
            'error': None
        }
        
        try:
            # Загружаем изображение
            image = self.load_image(image_path)
            original_shape = image.shape
            
            # Изменяем размер до целевого
            image = self.resize_to_target(image)
            
            # Удаляем фон
            image_no_bg, mask = self.remove_background(image)
            
            # Проверяем是否需要 заменять фон
            if self.background_config.get('replacement_enabled', True):
                ref_bg_path = self.background_config.get('reference_backgrounds', {}).get(frame_type)
                if ref_bg_path and Path(ref_bg_path).exists():
                    # Сравниваем текущий фон с эталонным
                    similarity = self.compare_backgrounds(image, cv2.imread(ref_bg_path))
                    result['metrics']['background_similarity'] = similarity
                    
                    threshold = self.background_config.get('similarity_threshold', 0.85)
                    if similarity < threshold:
                        image = self.replace_background(image_no_bg, mask, ref_bg_path)
                        result['metrics']['background_replaced'] = True
                    else:
                        result['metrics']['background_replaced'] = False
                else:
                    image = image_no_bg
            else:
                image = image_no_bg
            
            # Обнаруживаем главный объект
            object_bounds = self.detect_main_object(image, mask)
            result['metrics']['object_bounds'] = object_bounds
            
            # Получаем настройки виртуальных рамок
            virtual_frame = self.virtual_frames.get(frame_type, {})
            if custom_margins:
                virtual_frame.update(custom_margins)
            
            # Масштабируем объект к виртуальным рамкам
            scale_mode = virtual_frame.get('scale_mode', 'fit')
            image = self.scale_object_to_virtual_frame(image, object_bounds, virtual_frame, scale_mode)
            
            # Корректируем ориентацию
            image = self.correct_orientation(image)
            
            # Улучшаем качество
            quality_settings = custom_quality if custom_quality else self.quality_settings
            image = self.enhance_quality(image, quality_settings)
            
            # Сохраняем результат
            output_quality = self.config.get('output', {}).get('quality', 95)
            self.save_image(image, output_path, output_quality)
            
            result['success'] = True
            result['output_path'] = output_path
            result['metrics']['final_size'] = image.shape
            result['metrics']['original_size'] = original_shape
            
        except Exception as e:
            result['error'] = str(e)
            logger.error(f"Ошибка обработки изображения: {e}", exc_info=True)
        
        return result


# Фабрика процессоров изображений
def create_processor(config: Dict[str, Any]) -> ImageProcessor:
    """Создание процессора изображений на основе конфигурации"""
    return ImageProcessor(config)
