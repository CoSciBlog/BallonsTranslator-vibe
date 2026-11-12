import datetime
import logging
import unittest

from ballontranslator.utils.logger import ColoredFormatter, FORMAT


class ConsoleLoggerFormatterTests(unittest.TestCase):
    def test_console_output_starts_with_local_time(self) -> None:
        record = logging.LogRecord(
            'BallonTranslator',
            logging.DEBUG,
            __file__,
            42,
            'message',
            (),
            None,
            func='translate',
        )
        record.created = 1_700_000_000.0
        expected_time = datetime.datetime.fromtimestamp(
            record.created,
        ).strftime('%H:%M:%S')

        output = ColoredFormatter(FORMAT, use_color=False).format(record)

        self.assertEqual(
            output,
            f'[{expected_time}] [DEBUG  ] test_logger:translate:42 - message',
        )


if __name__ == '__main__':
    unittest.main()
