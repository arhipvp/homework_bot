import logging
import os
import time
from http import HTTPStatus
from sys import exit

import requests
import telegram
from dotenv import load_dotenv

import homework_exception

load_dotenv()
logger = logging.getLogger(__name__)


PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
TELEGRAM_TOKEN = os.getenv('TELEGRAM_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

RETRY_PERIOD = 600

ENDPOINT = 'https://practicum.yandex.ru/api/user_api/homework_statuses/'
HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}

HOMEWORK_VERDICTS = {
    'approved': 'Работа проверена: ревьюеру всё понравилось. Ура!',
    'reviewing': 'Работа взята на проверку ревьюером.',
    'rejected': 'Работа проверена: у ревьюера есть замечания.'
}


def check_tokens():
    """
    Проверяет доступность переменных окружения, которые необходимы для.
    работы программы. Если отсутствует хотя бы одна переменная
    окружения — продолжать работу бота нет смысла.
    """
    if PRACTICUM_TOKEN is None:
        logger.critical('Отсутствует токен Практикума')
        raise homework_exception.NoToken('Отсутствует токен Практикума')

    if TELEGRAM_TOKEN is None:
        logger.critical('Отсутствует токен Телеги')
        raise homework_exception.NoToken('Отсутствует токен Телеги')

    if TELEGRAM_CHAT_ID is None:
        logger.critical('Отсутствует id чата')
        raise homework_exception.NoToken('Отсутствует id чата')


def send_message(bot, message):
    """отправляет сообщение в Telegram чат, определяемый переменной окружения.
    TELEGRAM_CHAT_ID. Принимает на вход два параметра: экземпляр класса Bot
    и строку с текстом сообщения.
    """
    try:
        bot.send_message(TELEGRAM_CHAT_ID, message)
        logger.debug(f'Сообщение отправлено: {message}')
    except Exception as error:
        logger.error(f'Ошибка отправки сообщения в Телеграмм: : {error}')
        raise homework_exception.SendMessageError(
            'Не удается отправить сообщение в Телеграмм'
        )


def get_api_answer(timestamp):
    """делает запрос к единственному эндпоинту API-сервиса. В качестве.
    параметра в функцию передается временная метка. В случае успешного запроса
    должна вернуть ответ API, приведя его из формата JSON
    к типам данных Python.
    """
    try:
        payload = {'from_date': timestamp}
        answer = requests.get(ENDPOINT, headers=HEADERS, params=payload)
        if answer.status_code != HTTPStatus.OK:
            raise homework_exception.ApiAnswerIncorrect(str(answer))
        answer_dict = answer.json()
        return answer_dict
    except Exception as error:
        raise homework_exception.ApiDoesNotWork(f'API не работает: {error}')


def check_response(response):
    """проверяет ответ API на соответствие документации.
    В качестве параметра функция получает ответ API, приведенный
    к типам данных Python.
    """
    response_fields = [
        'id',
        'status',
        'homework_name',
        'reviewer_comment',
        'date_updated',
        'lesson_name',
    ]
    if not isinstance(response, dict):
        raise TypeError
    homework_list = response.get('homeworks')
    if not isinstance(homework_list, list):
        raise TypeError
    if len(homework_list) < 1:
        return homework_exception.ResponseError('Отсутствуют домашки')
    for homework in homework_list:
        for field in response_fields:
            if not homework.get(field):
                logger.error(
                    f'В ответе API отсутствует ожидаемый ключ - {field}'
                )
                return homework_exception.ResponseError(
                    f'В ответе API отсутствует ожидаемый ключ - {field}'
                )
    return homework_list


def parse_status(homework):
    """извлекает из информации о конкретной домашней работе статус.
    этой работы. В качестве параметра функция получает только один элемент
    из списка домашних работ. В случае успеха, функция возвращает
    подготовленную для отправки в Telegram строку, содержащую один из
    вердиктов словаря HOMEWORK_VERDICTS.
    """
    homework_name = homework.get('homework_name')
    if homework_name is None:
        raise homework_exception.ApiAnswerError('Нет ключа homework_name')

    if homework['status'] not in HOMEWORK_VERDICTS:
        raise homework_exception.HomeWorkIncorretStatus
    verdict = HOMEWORK_VERDICTS[homework['status']]
    return f'Изменился статус проверки работы "{homework_name}". {verdict}'


def main():
    """Основная логика работы бота."""
    check_tokens()

    bot = telegram.Bot(token=TELEGRAM_TOKEN)
    timestamp = int(time.time())
    old_answer = {'homeworks': ''}
    while True:
        try:
            new_answer = get_api_answer(timestamp)
            if check_response(new_answer) is False:
                logger.critical('Ответ API некорректный')
                exit('Ответ API некорректный')
            if new_answer['homeworks'] != old_answer['homeworks']:
                for homework in new_answer['homeworks']:
                    send_message(bot, parse_status(homework))
                old_answer = new_answer
            else:
                logger.debug('Опрос API. Обновлений нет')
        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            return message
        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
