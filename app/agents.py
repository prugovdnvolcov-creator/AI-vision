"""
Модуль ИИ-агентов для мониторинга, обработки и проверки качества
"""
import logging
import time
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable
from pathlib import Path
import threading
from queue import Queue, Empty
import json

logger = logging.getLogger(__name__)


class AgentMessage:
    """Класс сообщения для взаимодействия между агентами"""
    
    def __init__(self, msg_type: str, sender: str, data: Dict[str, Any], 
                 timestamp: datetime = None):
        self.type = msg_type
        self.sender = sender
        self.data = data
        self.timestamp = timestamp or datetime.now()
        self.id = f"{self.sender}_{int(time.time() * 1000)}"
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'type': self.type,
            'sender': self.sender,
            'data': self.data,
            'timestamp': self.timestamp.isoformat(),
            'id': self.id
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AgentMessage':
        msg = cls(
            msg_type=data['type'],
            sender=data['sender'],
            data=data['data'],
            timestamp=datetime.fromisoformat(data['timestamp']) if 'timestamp' in data else None
        )
        msg.id = data.get('id', msg.id)
        return msg


class MessageBus:
    """Шина сообщений для взаимодействия между агентами"""
    
    def __init__(self):
        self._queues: Dict[str, Queue] = {}
        self._subscribers: Dict[str, List[Callable]] = {}
        self._lock = threading.Lock()
    
    def register_agent(self, agent_id: str):
        """Регистрация агента в шине сообщений"""
        with self._lock:
            if agent_id not in self._queues:
                self._queues[agent_id] = Queue()
                self._subscribers[agent_id] = []
            logger.info(f"Агент {agent_id} зарегистрирован в шине сообщений")
    
    def send(self, target_agent: str, message: AgentMessage):
        """Отправка сообщения конкретному агенту"""
        with self._lock:
            if target_agent in self._queues:
                self._queues[target_agent].put(message)
                logger.debug(f"Сообщение отправлено агенту {target_agent}: {message.type}")
            else:
                logger.warning(f"Агент {target_agent} не найден")
    
    def broadcast(self, message: AgentMessage, exclude: Optional[str] = None):
        """Трансляция сообщения всем агентам"""
        with self._lock:
            for agent_id in self._queues.keys():
                if agent_id != exclude:
                    self._queues[agent_id].put(message)
            logger.debug(f"Сообщение транслировано всем агентам: {message.type}")
    
    def receive(self, agent_id: str, timeout: float = 1.0) -> Optional[AgentMessage]:
        """Получение сообщения агентом"""
        try:
            if agent_id in self._queues:
                message = self._queues[agent_id].get(timeout=timeout)
                return message
        except Empty:
            pass
        return None
    
    def subscribe(self, agent_id: str, callback: Callable[[AgentMessage], None]):
        """Подписка агента на события"""
        with self._lock:
            if agent_id in self._subscribers:
                self._subscribers[agent_id].append(callback)
    
    def notify_subscribers(self, agent_id: str, message: AgentMessage):
        """Уведомление подписчиков агента"""
        with self._lock:
            if agent_id in self._subscribers:
                for callback in self._subscribers[agent_id]:
                    try:
                        callback(message)
                    except Exception as e:
                        logger.error(f"Ошибка в callback агента {agent_id}: {e}")


class MonitorAgent:
    """Агент мониторинга Google Таблицы"""
    
    def __init__(self, message_bus: MessageBus, config: Dict[str, Any]):
        self.message_bus = message_bus
        self.config = config
        self.agent_id = "monitor"
        self.running = False
        self.thread = None
        self.processed_links = set()
        self.sheet_data = []
        
        # Для демонстрации без реального подключения к Google Sheets
        self.mock_mode = True
        
    def start(self):
        """Запуск агента мониторинга"""
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        logger.info("Агент мониторинга запущен")
    
    def stop(self):
        """Остановка агента мониторинга"""
        self.running = False
        if self.thread:
            self.thread.join()
        logger.info("Агент мониторинга остановлен")
    
    def _run(self):
        """Основной цикл работы агента"""
        check_interval = self.config.get('check_interval_seconds', 30)
        
        while self.running:
            try:
                # Проверяем наличие новых записей
                new_items = self._check_for_new_items()
                
                for item in new_items:
                    # Отправляем сообщение агенту обработки
                    message = AgentMessage(
                        msg_type="NEW_PHOTOS",
                        sender=self.agent_id,
                        data=item
                    )
                    self.message_bus.send("processor", message)
                    logger.info(f"Обнаружены новые фото для товара: {item.get('product_name')}")
                
            except Exception as e:
                logger.error(f"Ошибка в агенте мониторинга: {e}")
            
            time.sleep(check_interval)
    
    def _check_for_new_items(self) -> List[Dict[str, Any]]:
        """Проверка наличия новых элементов в таблице"""
        # В реальном режиме здесь будет подключение к Google Sheets
        if self.mock_mode:
            return self._mock_check()
        
        # TODO: Реализация подключения к Google Sheets
        return []
    
    def _mock_check(self) -> List[Dict[str, Any]]:
        """Моковая проверка для демонстрации"""
        # Возвращаем тестовые данные
        return []
    
    def mark_as_processed(self, product_name: str, photo_url: str, 
                         processing_time: datetime):
        """Отметка о успешной обработке"""
        # В реальном режиме обновляем Google Таблицу
        logger.info(f"Товар {product_name} обработан в {processing_time}")
        
        # Отправляем подтверждение
        message = AgentMessage(
            msg_type="PROCESSING_COMPLETE",
            sender=self.agent_id,
            data={
                'product_name': product_name,
                'photo_url': photo_url,
                'processing_time': processing_time.isoformat()
            }
        )
        self.message_bus.broadcast(message)
    
    def load_sheet_data(self) -> List[Dict[str, Any]]:
        """Загрузка данных из таблицы"""
        # TODO: Реализация загрузки из Google Sheets
        return self.sheet_data


class ProcessorAgent:
    """Агент обработки изображений"""
    
    def __init__(self, message_bus: MessageBus, config: Dict[str, Any], 
                 image_processor: Any):
        self.message_bus = message_bus
        self.config = config
        self.image_processor = image_processor
        self.agent_id = "processor"
        self.running = False
        self.thread = None
        self.processing_queue = Queue()
        self.retry_counts = {}
        self.batch_size = config.get('batch_size', 5)
        
    def start(self):
        """Запуск агента обработки"""
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        logger.info("Агент обработки запущен")
    
    def stop(self):
        """Остановка агента обработки"""
        self.running = False
        if self.thread:
            self.thread.join()
        logger.info("Агент обработки остановлен")
    
    def _run(self):
        """Основной цикл работы агента"""
        while self.running:
            try:
                # Получаем сообщение от монитора
                message = self.message_bus.receive(self.agent_id, timeout=1.0)
                
                if message and message.type == "NEW_PHOTOS":
                    self._add_to_queue(message.data)
                    
                    # Обрабатываем пакетом
                    self._process_batch()
                    
            except Exception as e:
                logger.error(f"Ошибка в агенте обработки: {e}")
    
    def _add_to_queue(self, item_data: Dict[str, Any]):
        """Добавление элемента в очередь обработки"""
        self.processing_queue.put(item_data)
        logger.info(f"Добавлено в очередь: {item_data.get('product_name')}")
    
    def _process_batch(self):
        """Пакетная обработка элементов"""
        batch = []
        while len(batch) < self.batch_size and not self.processing_queue.empty():
            try:
                item = self.processing_queue.get_nowait()
                batch.append(item)
            except Empty:
                break
        
        if batch:
            logger.info(f"Обработка пакета из {len(batch)} элементов")
            for item in batch:
                self._process_item(item)
    
    def _process_item(self, item_data: Dict[str, Any]):
        """Обработка одного элемента"""
        product_name = item_data.get('product_name', 'unknown')
        photo_urls = item_data.get('photo_urls', [])
        
        logger.info(f"Обработка фото товара: {product_name}")
        
        processed_count = 0
        for idx, photo_url in enumerate(photo_urls):
            try:
                # Определяем тип кадра (1, 2, 3, ...)
                frame_type = f"type_{idx + 1}" if idx < 3 else f"type_{3}({idx - 2})"
                
                # Формируем имя выходного файла
                suffix = "" if idx < 3 else f"({idx - 2})"
                output_name = f"{product_name}_{idx + 1}{suffix}.jpg"
                output_path = Path(self.config.get('output_directory', 'output/processed')) / output_name
                
                # Загружаем и обрабатываем изображение
                # В реальном режиме нужно скачать фото из облака
                result = self.image_processor.process_image(
                    image_path=photo_url,  # Здесь должен быть локальный путь
                    output_path=str(output_path),
                    frame_type=frame_type
                )
                
                if result['success']:
                    processed_count += 1
                    logger.info(f"Фото {idx + 1} обработано успешно")
                else:
                    logger.warning(f"Ошибка обработки фото {idx + 1}: {result['error']}")
                    
            except Exception as e:
                logger.error(f"Ошибка при обработке фото {idx + 1}: {e}")
        
        # Отправляем результат агенту проверки качества
        if processed_count > 0:
            message = AgentMessage(
                msg_type="PROCESSING_DONE",
                sender=self.agent_id,
                data={
                    'product_name': product_name,
                    'processed_count': processed_count,
                    'total_count': len(photo_urls),
                    'output_paths': [str(Path(self.config.get('output_directory')) / f"{product_name}_{i+1}.jpg") 
                                    for i in range(processed_count)]
                }
            )
            self.message_bus.send("quality_checker", message)
        else:
            # Попытка повторной обработки
            retry_key = f"{product_name}_{time.time()}"
            max_retries = self.config.get('max_retries', 2)
            
            if retry_key not in self.retry_counts:
                self.retry_counts[retry_key] = 0
            
            self.retry_counts[retry_key] += 1
            
            if self.retry_counts[retry_key] <= max_retries:
                logger.info(f"Повторная попытка обработки ({self.retry_counts[retry_key]}/{max_retries})")
                self.processing_queue.put(item_data)
            else:
                # Запрос ручного подтверждения
                message = AgentMessage(
                    msg_type="MANUAL_APPROVAL_NEEDED",
                    sender=self.agent_id,
                    data={
                        'product_name': product_name,
                        'retry_count': self.retry_counts[retry_key]
                    }
                )
                self.message_bus.send("quality_checker", message)
    
    def reprocess_with_settings(self, item_data: Dict[str, Any], 
                                custom_margins: Dict[str, float],
                                custom_quality: Dict[str, float]):
        """Повторная обработка с пользовательскими настройками"""
        # Сохраняем настройки для обучения
        self._log_manual_changes(item_data, custom_margins, custom_quality)
        
        # Добавляем в очередь с приоритетом
        self.processing_queue.put(item_data)
    
    def _log_manual_changes(self, item_data: Dict[str, Any], 
                           margins: Dict[str, float],
                           quality: Dict[str, float]):
        """Логирование ручных изменений для обучения ИИ"""
        log_entry = {
            'timestamp': datetime.now().isoformat(),
            'product_name': item_data.get('product_name'),
            'margins': margins,
            'quality': quality
        }
        
        log_file = Path('logs/manual_changes.jsonl')
        log_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')
        
        logger.info(f"Изменения залогированы для обучения: {item_data.get('product_name')}")


class QualityCheckerAgent:
    """Агент проверки качества обработки"""
    
    def __init__(self, message_bus: MessageBus, config: Dict[str, Any]):
        self.message_bus = message_bus
        self.config = config
        self.agent_id = "quality_checker"
        self.running = False
        self.thread = None
        self.min_quality_score = config.get('min_quality_score', 0.8)
        self.auto_approve_threshold = config.get('auto_approve_threshold', 0.95)
        
    def start(self):
        """Запуск агента проверки качества"""
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        logger.info("Агент проверки качества запущен")
    
    def stop(self):
        """Остановка агента проверки качества"""
        self.running = False
        if self.thread:
            self.thread.join()
        logger.info("Агент проверки качества остановлен")
    
    def _run(self):
        """Основной цикл работы агента"""
        while self.running:
            try:
                # Получаем сообщение от процессора
                message = self.message_bus.receive(self.agent_id, timeout=1.0)
                
                if message:
                    if message.type == "PROCESSING_DONE":
                        self._check_quality(message.data)
                    elif message.type == "MANUAL_APPROVAL_NEEDED":
                        self._request_manual_approval(message.data)
                    
            except Exception as e:
                logger.error(f"Ошибка в агенте проверки качества: {e}")
    
    def _check_quality(self, data: Dict[str, Any]):
        """Проверка качества обработки"""
        product_name = data.get('product_name')
        output_paths = data.get('output_paths', [])
        
        quality_scores = []
        
        for output_path in output_paths:
            # Вычисляем метрики качества
            score = self._calculate_quality_score(output_path)
            quality_scores.append(score)
        
        avg_score = sum(quality_scores) / len(quality_scores) if quality_scores else 0
        
        logger.info(f"Средний балл качества для {product_name}: {avg_score:.2f}")
        
        if avg_score >= self.auto_approve_threshold:
            # Автоматическое одобрение
            self._approve_processing(product_name, data)
        elif avg_score >= self.min_quality_score:
            # Требуется проверка
            self._request_review(product_name, data, avg_score)
        else:
            # Отправка на доработку
            self._send_for_revision(product_name, data)
    
    def _calculate_quality_score(self, image_path: str) -> float:
        """Вычисление балла качества изображения"""
        # Упрощенная реализация
        # В реальности здесь будет анализ резкости, шума, цветопередачи и т.д.
        
        try:
            import cv2
            import numpy as np
            
            image = cv2.imread(image_path)
            if image is None:
                return 0.0
            
            # Метрика резкости (варианс лапласиана)
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
            
            # Нормализуем до 0-1 (эмпирически)
            sharpness_score = min(laplacian_var / 1000, 1.0)
            
            # Метрика контраста
            contrast = np.std(gray)
            contrast_score = min(contrast / 100, 1.0)
            
            # Итоговый балл
            score = (sharpness_score * 0.6 + contrast_score * 0.4)
            
            return score
            
        except Exception as e:
            logger.error(f"Ошибка вычисления качества: {e}")
            return 0.5  # Возвращаем среднее значение при ошибке
    
    def _approve_processing(self, product_name: str, data: Dict[str, Any]):
        """Одобрение обработки"""
        processing_time = datetime.now()
        
        # Отправляем сообщение монитору для обновления таблицы
        message = AgentMessage(
            msg_type="APPROVED",
            sender=self.agent_id,
            data={
                'product_name': product_name,
                'processing_time': processing_time.isoformat(),
                'quality_score': data.get('quality_score')
            }
        )
        self.message_bus.send("monitor", message)
        
        logger.info(f"Обработка одобрена: {product_name}")
    
    def _request_review(self, product_name: str, data: Dict[str, Any], score: float):
        """Запрос ручной проверки"""
        message = AgentMessage(
            msg_type="REVIEW_REQUESTED",
            sender=self.agent_id,
            data={
                'product_name': product_name,
                'quality_score': score,
                'output_paths': data.get('output_paths')
            }
        )
        self.message_bus.broadcast(message)
        
        logger.info(f"Запрошена ручная проверка: {product_name} (score: {score:.2f})")
    
    def _send_for_revision(self, product_name: str, data: Dict[str, Any]):
        """Отправка на доработку"""
        message = AgentMessage(
            msg_type="REVISION_NEEDED",
            sender=self.agent_id,
            data=data
        )
        self.message_bus.send("processor", message)
        
        logger.info(f"Отправлено на доработку: {product_name}")
    
    def _request_manual_approval(self, data: Dict[str, Any]):
        """Запрос ручного подтверждения после неудачных попыток"""
        message = AgentMessage(
            msg_type="MANUAL_APPROVAL_REQUIRED",
            sender=self.agent_id,
            data=data
        )
        self.message_bus.broadcast(message)
        
        logger.warning(f"Требуется ручное подтверждение: {data.get('product_name')}")
    
    def submit_manual_approval(self, product_name: str, approved: bool, 
                               feedback: Optional[str] = None):
        """Отправка ручного подтверждения от оператора"""
        if approved:
            self._approve_processing(product_name, {})
        else:
            logger.info(f"Оператор отклонил обработку: {product_name}. Feedback: {feedback}")


# Фабрика агентов
def create_agents(message_bus: MessageBus, config: Dict[str, Any], 
                  image_processor: Any) -> Dict[str, Any]:
    """Создание всех агентов системы"""
    agents = {
        'monitor': MonitorAgent(message_bus, config),
        'processor': ProcessorAgent(message_bus, config, image_processor),
        'quality_checker': QualityCheckerAgent(message_bus, config)
    }
    
    # Регистрируем агентов в шине сообщений
    for agent_id, agent in agents.items():
        message_bus.register_agent(agent_id)
    
    return agents
