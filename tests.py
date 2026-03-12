import gzip
import json
from typing import Generator

import pytest
from datetime import datetime
from pathlib import Path

from log_analyzer import (
    calculate_median,
    parse_config_file,
    find_log_file,
    parse_log_file,
    log_file_was_proceed,
    generate_report,
    render_report,
    Config,
    LogFile,
    ParsedLogLine,
    get_report_name,
)

# --- calculate_median ---


def test_median_empty():
    assert calculate_median([]) == 0.0


def test_median_odd():
    assert calculate_median([1.0, 2.0, 3.0]) == 2.0


def test_median_even():
    assert calculate_median([1.0, 2.0, 3.0, 4.0]) == 2.5


# --- parse_config_file ---


def test_parse_config_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        parse_config_file(Config(), tmp_path / "nonexistent.json")


def test_parse_config_file_invalid_json(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text("not a json")
    with pytest.raises(json.JSONDecodeError):
        parse_config_file(Config(), cfg)


def test_parse_config_file_partial_override(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"REPORT_SIZE": 500}))
    result = parse_config_file(Config(), cfg)
    assert result.REPORT_SIZE == 500
    assert result.LOG_DIR == Config().LOG_DIR


def test_parse_config_file_unknown_keys_ignored(tmp_path):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"UNKNOWN_KEY": "value", "REPORT_SIZE": 42}))
    result = parse_config_file(Config(), cfg)
    assert result.REPORT_SIZE == 42
    assert not hasattr(result, "UNKNOWN_KEY")


# --- find_log_file ---


def test_find_log_file_empty_dir(tmp_path):
    with pytest.raises(FileNotFoundError):
        find_log_file(tmp_path)


def test_find_log_file_returns_latest(tmp_path):
    (tmp_path / "nginx-access-ui.log-20230101").touch()
    (tmp_path / "nginx-access-ui.log-20230201").touch()
    result = find_log_file(tmp_path)
    assert result.date == datetime(2023, 2, 1)


def test_find_log_file_gz(tmp_path):
    (tmp_path / "nginx-access-ui.log-20230101.gz").touch()
    result = find_log_file(tmp_path)
    assert result.is_gzipped is True


def test_find_log_file_skips_invalid_date(tmp_path):
    (tmp_path / "nginx-access-ui.log-99999999").touch()
    with pytest.raises(FileNotFoundError):
        find_log_file(tmp_path)


# --- parse_log_file ---
VALID_LOG_LINES = [
    """1.196.116.32 -  - [29/Jun/2017:03:50:22 +0300] "GET /api/v2/banner/25019354 HTTP/1.1" 200 927 "-" "Lynx/2.8.8dev.9 libwww-FM/2.14 SSL-MM/1.4.1 GNUTLS/2.10.5" "-" "1498697422-2190034393-4708-9752759" "dc7161be3" 0.390""",
    """1.99.174.176 3b81f63526fa8  - [29/Jun/2017:03:50:22 +0300] "GET /api/1/photogenic_banners/list/?server_name=WIN7RB4 HTTP/1.1" 200 12 "-" "Python-urllib/2.7" "-" "1498697422-32900793-4708-9752770" "-" 0.133""",
    """1.169.137.128 -  - [29/Jun/2017:03:50:22 +0300] "GET /api/v2/banner/16852664 HTTP/1.1" 200 19415 "-" "Slotovod" "-" "1498697422-2118016444-4708-9752769" "712e90144abee9" 0.199""",
    """1.199.4.96 -  - [29/Jun/2017:03:50:22 +0300] "GET /api/v2/slot/4705/groups HTTP/1.1" 200 2613 "-" "Lynx/2.8.8dev.9 libwww-FM/2.14 SSL-MM/1.4.1 GNUTLS/2.10.5" "-" "1498697422-3800516057-4708-9752745" "2a828197ae235b0b3cb" 0.704""",
    """1.168.65.96 -  - [29/Jun/2017:03:50:22 +0300] "GET /api/v2/internal/banner/24294027/info HTTP/1.1" 200 407 "-" "-" "-" "1498697422-2539198130-4709-9928846" "89f7f1be37d" 0.146""",
]


def make_log_file(tmp_path: Path, lines: list[str], gzipped: bool = False) -> LogFile:
    if gzipped:
        path = tmp_path / "nginx-access-ui.log-20230101.gz"
        with gzip.open(path, "wt", encoding="utf-8") as f:
            f.write("\n".join(lines))
    else:
        path = tmp_path / "nginx-access-ui.log-20230101"
        path.write_text("\n".join(lines), encoding="utf-8")
    return LogFile(path=path, date=datetime(2023, 1, 1), is_gzipped=gzipped)


def test_parse_log_file_valid_line(tmp_path):
    lf = make_log_file(tmp_path, VALID_LOG_LINES)
    results = list(parse_log_file(lf))
    assert len(results) == 5
    assert results[0].url == "/api/v2/banner/25019354"
    assert results[0].request_time == pytest.approx(0.390)


def test_parse_log_file_skips_invalid(tmp_path):
    lf = make_log_file(tmp_path, ["bad line"] + VALID_LOG_LINES)
    results = list(parse_log_file(lf, max_parse_error_rate=0.9))
    assert len(results) == 5


def test_parse_log_file_error_rate_exceeded(tmp_path):
    lf = make_log_file(tmp_path, ["bad line"] * 5 + VALID_LOG_LINES)
    with pytest.raises(ValueError, match="Parse error rate exceeded"):
        list(parse_log_file(lf, max_parse_error_rate=0.5))


def test_parse_log_file_gz(tmp_path):
    lf = make_log_file(tmp_path, VALID_LOG_LINES, gzipped=True)
    results = list(parse_log_file(lf))
    assert len(results) == 5


# --- get_report_name ---


def test_get_report_name():
    date = datetime(2023, 1, 1)
    assert get_report_name(date) == "report-2023.01.01.html"


# --- log_file_was_proceed ---


def test_log_file_was_proceed_no_report(tmp_path):
    log_name = "nginx-access-ui.log-20230101"
    date = datetime(2023, 1, 1)
    report_name = get_report_name(date)
    lf = LogFile(path=tmp_path / log_name, date=date)
    assert log_file_was_proceed(tmp_path / report_name, lf) is False


def test_log_file_was_proceed_matching_metadata(tmp_path):
    log_path = tmp_path / "nginx-access-ui.log-20230101"
    log_path.write_text("data")
    stat = log_path.stat()
    metadata = json.dumps({"st_mtime": int(stat.st_mtime), "st_size": stat.st_size})
    date = datetime(2023, 1, 1)
    report_path = tmp_path / get_report_name(date)
    report_path.write_text(f"<!--METADATA: {metadata}-->\n<html></html>")
    lf = LogFile(path=log_path, date=date)
    assert log_file_was_proceed(report_path, lf) is True


def test_log_file_was_proceed_changed_file(tmp_path):
    log_path = tmp_path / "nginx-access-ui.log-20230101"
    log_path.write_text("data")
    metadata = json.dumps({"st_mtime": 0, "st_size": 0})
    date = datetime(2023, 1, 1)
    report_path = tmp_path / get_report_name(date)
    report_path.write_text(f"<!--METADATA: {metadata}-->\n<html></html>")
    lf = LogFile(path=log_path, date=date)
    assert log_file_was_proceed(report_path, lf) is False


# --- generate_report ---
def parsed_log_lines_generator(
    lines: list[ParsedLogLine],
) -> Generator[ParsedLogLine, None, None]:
    for line in lines:
        yield line


def test_generate_report_basic():
    lines = [
        ParsedLogLine(url="/a", request_time=1.0),
        ParsedLogLine(url="/a", request_time=3.0),
        ParsedLogLine(url="/b", request_time=2.0),
    ]
    result = generate_report(parsed_log_lines_generator(lines), report_size=10)
    assert result[0].url == "/a"
    assert result[1].url == "/b"
    urls = {r.url: r for r in result}
    assert urls["/a"].count == 2
    assert urls["/a"].time_sum == pytest.approx(4.0)
    assert urls["/a"].time_max == pytest.approx(3.0)
    assert urls["/a"].time_med == pytest.approx(2.0)


def test_generate_report_size_limit():
    lines = [ParsedLogLine(url=f"/{i}", request_time=float(i)) for i in range(20)]
    result = generate_report(parsed_log_lines_generator(lines), report_size=5)
    assert len(result) == 5


def test_generate_report_sorted_by_time_sum():
    lines = [
        ParsedLogLine(url="/slow", request_time=10.0),
        ParsedLogLine(url="/fast", request_time=0.1),
    ]
    result = generate_report(parsed_log_lines_generator(lines))
    assert result[0].url == "/slow"


# --- render_report ---


def test_report_template_rendering(tmp_path):
    template = Path(__file__).parent / Config().REPORT_TEMPLATE
    log_path = tmp_path / "nginx-access-ui.log-20230101"
    log_path.write_text("x")
    date = datetime(2023, 1, 1)
    lf = LogFile(path=log_path, date=date)
    out = tmp_path / get_report_name(date)
    render_report([], template, out, lf)
    assert log_file_was_proceed(out, lf) is True
