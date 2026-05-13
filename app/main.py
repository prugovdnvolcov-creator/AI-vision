"""
Flask веб-приложение для системы обработки изображений
"""
from flask import Flask, render_template, request, jsonify, send_from_directory
from flask_cors import CORS
import logging
from pathlib import Path
import json
from datetime import datetime
from typing import Dict, Any

from app.config_manager import config_manager, ConfigManager
from app.image_processor import create_processor
from app.agents import MessageBus, create_agents

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/app.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# Глобальные объекты
message_bus = MessageBus()
agents = {}
image_processor = None


def initialize_system():
    """Инициализация системы"""
    global image_processor, agents
    
    # Загружаем конфигурацию
    config = config_manager.load_config()
    
    # Создаем процессор изображений
    processor_config = config.get('image_processing', {})
    processor_config.update(config.get('virtual_frames', {}))
    processor_config.update(config.get('background', {}))
    processor_config.update(config.get('output', {}))
    
    image_processor = create_processor(processor_config)
    
    # Создаем агентов
    agent_config = {
        **config.get('ai_agents', {}),
        'output_directory': config.get('output', {}).get('directory', 'output/processed')
    }
    
    agents = create_agents(message_bus, agent_config, image_processor)
    
    logger.info("Система инициализирована")


@app.route('/')
def index():
    """Главная страница"""
    return render_template('index.html')


@app.route('/api/config', methods=['GET'])
def get_config():
    """Получение текущей конфигурации"""
    return jsonify(config_manager.config)


@app.route('/api/config', methods=['POST'])
def update_config():
    """Обновление конфигурации"""
    try:
        new_config = request.json
        config_manager.config.update(new_config)
        config_manager.save_config()
        return jsonify({'success': True, 'message': 'Конфигурация сохранена'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/config/reset', methods=['POST'])
def reset_config():
    """Сброс конфигурации к настройкам по умолчанию"""
    try:
        config_manager.reset_to_defaults()
        return jsonify({'success': True, 'message': 'Конфигурация сброшена'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/config/virtual-frame/<frame_type>', methods=['PUT'])
def update_virtual_frame(frame_type: str):
    """Обновление виртуальных рамок"""
    try:
        margins = request.json
        success = config_manager.update_virtual_frame(frame_type, margins)
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Invalid frame type'}), 400
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/config/quality', methods=['PUT'])
def update_quality_settings():
    """Обновление настроек качества"""
    try:
        settings = request.json
        success = config_manager.update_quality_settings(settings)
        if success:
            return jsonify({'success': True})
        else:
            return jsonify({'success': False, 'error': 'Failed to update'}), 400
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/queue', methods=['GET'])
def get_processing_queue():
    """Получение очереди обработки"""
    # В реальном режиме нужно получать данные из Google Sheets
    mock_queue = [
        {
            'id': 1,
            'product_name': 'Торт Шоколадный',
            'sku': 'CAKE001',
            'photo_urls': ['https://example.com/photo1.jpg'],
            'status': 'pending',
            'progress': 0,
            'created_at': datetime.now().isoformat(),
            'type': 'type_1'
        },
        {
            'id': 2,
            'product_name': 'Салат Цезарь',
            'sku': 'SALAD001',
            'photo_urls': ['https://example.com/photo2.jpg'],
            'status': 'processing',
            'progress': 45,
            'created_at': datetime.now().isoformat(),
            'type': 'type_1'
        },
        {
            'id': 3,
            'product_name': 'Пицца Маргарита',
            'sku': 'PIZZA001',
            'photo_urls': ['https://example.com/photo3.jpg'],
            'status': 'completed',
            'progress': 100,
            'created_at': datetime.now().isoformat(),
            'type': 'type_1',
            'processed_at': datetime.now().isoformat()
        }
    ]
    return jsonify(mock_queue)


@app.route('/api/queue/<int:item_id>', methods=['GET'])
def get_queue_item(item_id: int):
    """Получение элемента очереди с деталями"""
    # Моковые данные
    item = {
        'id': item_id,
        'product_name': 'Торт Шоколадный',
        'sku': 'CAKE001',
        'photo_urls': ['https://example.com/photo1.jpg'],
        'status': 'processing',
        'progress': 45,
        'type': 'type_1',
        'preview_url': '/static/preview/sample.jpg',
        'margins': {
            'margin_top': 15,
            'margin_bottom': 15,
            'margin_left': 15,
            'margin_right': 15
        },
        'quality_settings': {
            'sharpness': 1.5,
            'contrast': 1.1,
            'saturation': 1.0,
            'brightness': 1.0
        },
        'change_history': []
    }
    return jsonify(item)


@app.route('/api/queue/<int:item_id>/process', methods=['POST'])
def reprocess_item(item_id: int):
    """Повторная обработка элемента"""
    try:
        data = request.json
        custom_margins = data.get('margins', {})
        custom_quality = data.get('quality', {})
        new_type = data.get('type')
        
        # Логирование изменений
        change_log = {
            'item_id': item_id,
            'timestamp': datetime.now().isoformat(),
            'margins': custom_margins,
            'quality': custom_quality,
            'type': new_type
        }
        
        # Сохраняем в лог для обучения
        log_file = Path('logs/manual_changes.jsonl')
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(change_log, ensure_ascii=False) + '\n')
        
        # Отправляем на обработку
        if 'processor' in agents:
            # В реальном режиме вызываем агент
            pass
        
        return jsonify({
            'success': True,
            'message': 'Элемент отправлен на обработку'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/queue/<int:item_id>/save', methods=['POST'])
def save_item_changes(item_id: int):
    """Сохранение изменений элемента"""
    try:
        data = request.json
        
        # Логирование изменений
        change_log = {
            'item_id': item_id,
            'timestamp': datetime.now().isoformat(),
            'action': 'manual_save',
            'changes': data
        }
        
        log_file = Path('logs/manual_changes.jsonl')
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(change_log, ensure_ascii=False) + '\n')
        
        return jsonify({
            'success': True,
            'message': 'Изменения сохранены'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/process', methods=['POST'])
def process_image():
    """Обработка изображения"""
    try:
        data = request.json
        image_path = data.get('image_path')
        output_path = data.get('output_path')
        frame_type = data.get('frame_type', 'type_1')
        custom_margins = data.get('margins')
        custom_quality = data.get('quality')
        
        if not image_path or not output_path:
            return jsonify({'success': False, 'error': 'Missing paths'}), 400
        
        result = image_processor.process_image(
            image_path=image_path,
            output_path=output_path,
            frame_type=frame_type,
            custom_margins=custom_margins,
            custom_quality=custom_quality
        )
        
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/agents/status', methods=['GET'])
def get_agents_status():
    """Получение статуса агентов"""
    status = {}
    for agent_id, agent in agents.items():
        status[agent_id] = {
            'running': agent.running,
            'thread_alive': agent.thread.is_alive() if agent.thread else False
        }
    return jsonify(status)


@app.route('/api/agents/start', methods=['POST'])
def start_agents():
    """Запуск агентов"""
    try:
        for agent in agents.values():
            agent.start()
        return jsonify({'success': True, 'message': 'Агенты запущены'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/agents/stop', methods=['POST'])
def stop_agents():
    """Остановка агентов"""
    try:
        for agent in agents.values():
            agent.stop()
        return jsonify({'success': True, 'message': 'Агенты остановлены'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@app.route('/api/logs', methods=['GET'])
def get_logs():
    """Получение логов"""
    log_file = Path('logs/app.log')
    if log_file.exists():
        with open(log_file, 'r', encoding='utf-8') as f:
            logs = f.readlines()[-100:]  # Последние 100 строк
        return jsonify({'logs': logs})
    return jsonify({'logs': []})


@app.route('/api/manual-changes', methods=['GET'])
def get_manual_changes():
    """Получение истории ручных изменений"""
    log_file = Path('logs/manual_changes.jsonl')
    changes = []
    if log_file.exists():
        with open(log_file, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    changes.append(json.loads(line))
                except:
                    pass
    return jsonify({'changes': changes[-50:]})  # Последние 50 записей


@app.route('/static/<path:filename>')
def serve_static(filename):
    """Раздача статических файлов"""
    return send_from_directory('static', filename)


if __name__ == '__main__':
    # Инициализация системы
    initialize_system()
    
    # Запуск веб-сервера
    host = config_manager.get('web_interface.host', '0.0.0.0')
    port = config_manager.get('web_interface.port', 5000)
    
    logger.info(f"Запуск сервера на {host}:{port}")
    app.run(host=host, port=port, debug=True)
