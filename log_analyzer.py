# log_format ui_short '$remote_addr  $remote_user $http_x_real_ip [$time_local] "$request" '
#                     '$status $body_bytes_sent "$http_referer" '
#                     '"$http_user_agent" "$http_x_forwarded_for" "$http_X_REQUEST_ID" "$http_X_RB_USER" '
#                     '$request_time';
import logging
import string
import sys
import re
import gzip
from collections import defaultdict
from datetime import datetime
import json
import argparse
from dataclasses import dataclass, asdict, field, replace, fields
from pathlib import Path
from typing import Generator

import structlog


@dataclass(slots=True, frozen=True)
class Config:
    LOG_DIR: str = "nginx_logs"  # Directory where log files are located
    REPORT_DIR: str = "analysis_reports"  # Directory where reports should be saved
    REPORT_TEMPLATE: str = "report.html"  # Path to the report template file
    REPORT_SIZE: int = 1000  # Number of top URLs to include in the report
    LOG_FILE: str = (
        ""  # Path to log file for logging (if empty, logs will be printed to stdout)
    )
    MAX_PARSE_ERROR_RATE: float = (
        0.5  # Maximum allowed parse error rate (e.g., 0.1 for 10%)
    )


LOG_PATTERN = re.compile(
    r"(?P<remote_addr>\S+)\s+"
    r"(?P<remote_user>\S+)\s+"
    r"(?P<http_x_real_ip>\S+)\s+"
    r"\[(?P<time_local>[^\]]+)\]\s+"
    r'\"(?P<request>[^"]+)\"\s+'
    r"(?P<status>\d{3})\s+"
    r"(?P<body_bytes_sent>\d+)\s+"
    r'\"(?P<http_referer>[^"]*)\"\s+'
    r'\"(?P<http_user_agent>[^"]*)\"\s+'
    r'\"(?P<http_x_forwarded_for>[^"]*)\"\s+'
    r'\"(?P<http_x_request_id>[^"]*)\"\s+'
    r'\"(?P<http_x_rb_user>[^"]*)\"\s+'
    r"(?P<request_time>\d+\.\d+)"
)

REQUEST_PATTERN = re.compile(
    r"(?P<method>\S+)\s+"  # Method (GET, POST, etc.)
    r"(?P<url>\S+)"  # URL
    r"(?:\s+(?P<http>HTTP/\d\.\d))?"  # HTTP version (optional)
)


@dataclass(slots=True, frozen=True)
class URLReport:
    url: str = ""  # URL
    count: int = 0  # Number of requests to this URL
    count_perc: float = 0  # Percentage of requests to this URL among all requests (%)
    time_sum: float = 0  # Total time spent on requests to this URL
    time_perc: float = 0  # Percentage of time spent on requests to this URL among total time spent on all requests (%)
    time_avg: float = 0  # Average time spent on requests to this  URL
    time_max: float = 0  # Maximum time spent on a single request to this URL
    time_med: float = 0  # Median time spent on requests to this URL


@dataclass(slots=True, frozen=True)
class ParsedLogLine:
    url: str
    request_time: float


@dataclass(slots=True, frozen=True)
class LogFile:
    path: Path
    date: datetime
    is_gzipped: bool = False


@dataclass(slots=True)
class URLStats:
    time_sum: float = 0
    req_times: list[float] = field(default_factory=list)

    def add(self, time: float) -> None:
        self.time_sum += time
        self.req_times.append(time)


def calculate_median(sorted_data: list[float]) -> float:
    n = len(sorted_data)
    if n == 0:
        return 0.0
    if n % 2 == 1:
        return sorted_data[n // 2]
    else:
        return (sorted_data[n // 2 - 1] + sorted_data[n // 2]) / 2


@dataclass
class Report:
    stats: defaultdict[str, URLStats] = field(
        default_factory=lambda: defaultdict(URLStats)
    )
    requests_count: int = 0
    requests_time_sum: float = 0
    report_size: int = 1000

    def add_record(self, url: str, req_time: float) -> None:
        self.stats[url].add(req_time)
        self.requests_count += 1
        self.requests_time_sum += req_time

    def calculate(self) -> list[URLReport]:
        log.info(
            "Calculating report data...",
            requests_count=self.requests_count,
            requests_time=int(self.requests_time_sum),
            unique_urls=len(self.stats),
        )
        data: list[URLReport] = []
        for url, stat in sorted(
            self.stats.items(), key=lambda i: i[1].time_sum, reverse=True
        )[: self.report_size]:
            count = len(stat.req_times)
            sorted_times = sorted(stat.req_times)

            data.append(
                URLReport(
                    url=url,
                    count=count,
                    count_perc=round(count / self.requests_count * 100, 3),
                    time_sum=round(stat.time_sum, 3),
                    time_perc=round(stat.time_sum / self.requests_time_sum * 100, 3),
                    time_avg=round(stat.time_sum / count, 3),
                    time_max=round(sorted_times[-1], 3),
                    time_med=round(calculate_median(sorted_times), 3),
                )
            )

        return data


LOGGING_LEVEL = logging.INFO
log = structlog.get_logger()


def setup_logging(log_file: str) -> None:
    """
    Configures structlog to render JSON and output to file or stdout.
    """
    # -- Shared processors (run for every log event, before formatting) -------
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.format_exc_info,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.UnicodeDecoder(),
    ]

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(LOGGING_LEVEL)

    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_formatter = structlog.stdlib.ProcessorFormatter(
            processor=structlog.processors.JSONRenderer(sort_keys=False),
            foreign_pre_chain=shared_processors,
        )
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)
    else:
        console_handler = logging.StreamHandler(sys.stdout)
        console_formatter = structlog.stdlib.ProcessorFormatter(
            processor=structlog.dev.ConsoleRenderer(),
            foreign_pre_chain=shared_processors,
        )
        console_handler.setFormatter(console_formatter)
        root_logger.addHandler(console_handler)

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


def parse_config_file(default_config: Config, config_file_path: Path) -> Config:
    root = Path(__file__).parent
    if not config_file_path.exists() and not (root / config_file_path).exists():
        log.error(
            "Config file not found",
            config_file_path=config_file_path,
            config_file_path_with_root=root / config_file_path,
        )
        raise FileNotFoundError
    config_path = (
        config_file_path if config_file_path.exists() else root / config_file_path
    )
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            file_config = dict(json.load(f))
    except (json.JSONDecodeError, UnicodeDecodeError, PermissionError, TypeError) as e:
        log.error(
            "Error reading config file", error=str(e), config_file_path=config_path
        )
        raise

    valid_keys = {f.name for f in fields(Config)}
    filtered_file_config = {k: v for k, v in file_config.items() if k in valid_keys}
    combined_config = replace(default_config, **filtered_file_config)
    log.debug("Runtime configuration", config=combined_config)

    return combined_config


def find_log_file(log_directory: Path) -> LogFile:
    log.info("Searching for log files in directory", log_directory=log_directory)
    log_file_filter = re.compile(r"^nginx-access-ui\.log-(\d{8})(\.gz)?$")

    last_lf: tuple[Path, datetime, bool] | None = None
    for lf in log_directory.iterdir():
        if not lf.is_file():
            continue
        match = log_file_filter.match(lf.name)
        if not match:
            continue
        date_str, gz_ext = match.groups()
        try:
            lf_date = datetime.strptime(date_str, "%Y%m%d")
        except ValueError:
            log.info(
                "Skipping file with invalid date format",
                file_name=lf.name,
                date_str=date_str,
            )
            continue
        if last_lf is None or lf_date > last_lf[1]:
            last_lf = (lf, lf_date, gz_ext is not None)
        log.debug("Found log file", file_name=lf.name, date=lf_date)
    if last_lf is None:
        log.info("No valid log files found in directory", log_directory=log_directory)
        raise FileNotFoundError("No valid log files found")

    return LogFile(path=last_lf[0], date=last_lf[1], is_gzipped=last_lf[2])


def get_report_name(date: datetime) -> str:
    return f"report-{date.strftime('%Y.%m.%d')}.html"


def extract_log_file_metadata(report_path: Path) -> dict[str, int]:
    with open(report_path, "r", encoding="utf-8") as f:
        line = f.readline().rstrip()
        match = re.match(r"^<!--METADATA: (.*)-->$", line)
        if not match:
            log.info("Failed to parse log file metadata", report_path=report_path)
            raise ValueError()
        data = json.loads(match.group(1))
        if "st_mtime" not in data or "st_size" not in data:
            log.error(
                "Metadata missing required fields",
                report_path=report_path,
                metadata=data,
            )
            raise ValueError()
        return {"st_mtime": int(data["st_mtime"]), "st_size": int(data["st_size"])}


def log_file_was_proceed(report_path: Path, log_file: LogFile) -> bool:
    if not report_path.exists():
        return False
    try:
        metadata = extract_log_file_metadata(report_path)
    except ValueError:
        return False
    lf_stat = log_file.path.stat()
    if (
        int(lf_stat.st_mtime) != metadata["st_mtime"]
        or lf_stat.st_size != metadata["st_size"]
    ):
        log.info(
            "Log file has changed since last report",
            log_file_path=log_file.path,
            report_path=report_path,
            log_file_stat={"st_mtime": lf_stat.st_mtime, "st_size": lf_stat.st_size},
            report_metadata=metadata,
        )
        return False
    return True


def parse_log_file(
    log_file: LogFile, max_parse_error_rate: float = 0.5
) -> Generator[ParsedLogLine, None, None]:
    """
    :param log_file:
    :param max_parse_error_rate:
    :return:
    """
    log.info("Parsing log file...", **asdict(log_file))
    parse_error_count = 0
    parsed_lines = 0
    opener = gzip.open if log_file.is_gzipped else open
    with opener(log_file.path, "rt", encoding="utf-8") as f:
        for line in f:
            parsed_lines += 1
            line = line.rstrip()
            match = LOG_PATTERN.match(line)
            if not match:
                log.debug("Skipping malformed log line", line=line)
                parse_error_count += 1
                continue

            data = match.groupdict()
            request = data["request"]
            req_match = REQUEST_PATTERN.match(request)
            if not req_match:
                log.debug(
                    "Skipping malformed log line (broken request data)", line=line
                )
                parse_error_count += 1
                continue
            try:
                time = float(data["request_time"])
            except ValueError:
                log.debug(
                    "Skipping malformed log line (broken request data)", line=line
                )
                parse_error_count += 1
                continue

            yield ParsedLogLine(url=req_match.groupdict()["url"], request_time=time)

    if parse_error_count / parsed_lines >= max_parse_error_rate:
        log.error(
            "Parse error rate exceeded threshold",
            log_file_path=log_file.path,
            parse_error_count=parse_error_count,
            parsed_lines=parsed_lines,
            max_parse_error_rate=max_parse_error_rate,
        )
        raise ValueError("Parse error rate exceeded threshold")
    log.debug(
        "Parse error rate",
        log_file_path=log_file.path,
        parse_error_rate=round(parse_error_count / parsed_lines, 3),
        max_parse_error_rate=max_parse_error_rate,
    )


def generate_report(
    log_data: Generator[ParsedLogLine, None, None], report_size: int = 1000
) -> list[URLReport]:
    """
    Report data fields:
    url: str = ""               # URL
    count: int = 0              # Number of requests to this URL
    count_perc: float = 0       # Percentage of requests to this URL among all requests (%)
    time_sum: float = 0         # Total time spent on requests to this URL
    time_perc: float = 0        # Percentage of time spent on requests to this URL among total time spent on all requests (%)
    time_avg: float = 0         # Average time spent on requests to this  URL
    time_max: float = 0         # Maximum time spent on a single request to this URL
    time_med: float = 0         # Median time spent on requests to this URL
    req_times: dict[str, int]   # List of request times for this URL, used to calculate median time. Key is request time as string, value is count of requests with this time
    :param log_data:
    :param report_size:
    :return:
    """

    report = Report(report_size=report_size)

    for entry in log_data:
        report.add_record(entry.url, entry.request_time)

    return report.calculate()


def render_report(
    report_data: list[URLReport],
    template_path: Path,
    report_path: Path,
    log_file: LogFile,
) -> None:
    log.info(
        "Rendering report...", template_path=template_path, report_path=report_path
    )
    with open(template_path, "r") as f:
        template = f.read()
    metadata = json.dumps(
        {
            "st_mtime": log_file.path.stat().st_mtime,
            "st_size": log_file.path.stat().st_size,
        }
    )
    json_report_data = json.dumps([asdict(r) for r in report_data], ensure_ascii=False)
    log.debug(
        "Report data prepared for rendering",
        metadata=metadata,
        table_json=json_report_data,
    )
    with open(report_path, "w") as f:
        f.write(
            string.Template(template).substitute(
                json_metadata=metadata, table_json=json_report_data
            )
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "-c",
        "--config",
        default="config.json",
        help="Path to config file in json format",
    )
    args = parser.parse_args()
    config_file_path = Path(args.config)
    try:
        config = parse_config_file(Config(), config_file_path)
    except (
        FileNotFoundError,
        json.JSONDecodeError,
        UnicodeDecodeError,
        PermissionError,
        TypeError,
    ):
        sys.exit(1)

    setup_logging(config.LOG_FILE)

    root = Path(__file__).parent
    template_path = root / config.REPORT_TEMPLATE
    if not template_path.exists():
        log.error("Report template file not found", template_path=template_path)
        exit(1)

    log_dir = Path(config.LOG_DIR)
    if not (log_dir.exists() and log_dir.is_dir()):
        log.error("Log directory not found", log_directory=log_dir)
        sys.exit(1)
    try:
        log_file = find_log_file(log_dir)
    except FileNotFoundError:
        sys.exit(0)

    report_path = Path(config.REPORT_DIR) / get_report_name(log_file.date)
    if log_file_was_proceed(report_path, log_file):
        log.info(
            "Log file was already processed to report",
            log_file_path=log_file.path,
            report_path=report_path,
        )
        sys.exit(0)
    try:
        data = generate_report(
            parse_log_file(log_file, config.MAX_PARSE_ERROR_RATE), config.REPORT_SIZE
        )
    except ValueError as e:
        log.error("Failed to generate report", error=str(e))
        sys.exit(1)
    try:
        render_report(data, template_path, report_path, log_file)
    except FileNotFoundError as e:
        log.error("Failed to render report", error=str(e), report_path=report_path)
        sys.exit(1)
    log.info(
        "Report generated successfully!",
        report_path=report_path,
        log_file_path=log_file.path,
    )


if __name__ == "__main__":
    setup_logging("")
    try:
        main()
    except KeyboardInterrupt:
        log.error("Interrupted by user")
        sys.exit(130)
    except Exception as e:
        log.error("Unexpected error occurred", error=str(e), exc_info=True)
        sys.exit(1)
