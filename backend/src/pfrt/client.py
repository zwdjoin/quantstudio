"""Preview a selected synthetic JSON file via the local PFRT service."""
import argparse
from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path

from .datasets.model import utc
from .preview import MAX_BYTES, preview, unique_object
from .protocol import MAX_RESPONSE, preview_token


class ClientError(Exception):
    """Only fixed, safe messages may be displayed to the terminal."""


def submit(port, token, raw, as_of):
    # HTTPConnection connects directly, ignores proxy settings and never redirects.
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("POST", "/preview", body=raw, headers={
            "Content-Type": "application/json",
            "X-As-Of": as_of,
            "Authorization": "Bearer " + token,
        })
        response = connection.getresponse()
        if response.status != 200:
            message = {
                401: "令牌无效，请核对客户端和服务端的 QS_PREVIEW_TOKEN",
                403: "本机访问被拒绝",
                413: "请求或响应超过大小限制",
                422: "请检查合成数据格式、来源、时间及重复修订",
                503: "服务端未启用预览，请检查 QS_PREVIEW_TOKEN",
            }.get(response.status, "预览请求失败")
            raise ClientError(f"HTTP {response.status} · {message}")
        body = response.read(MAX_RESPONSE + 1)
        if len(body) > MAX_RESPONSE or response.length:
            raise ClientError("服务响应过大或不完整")
    finally:
        connection.close()

    try:
        result = json.loads(body.decode("utf-8"), object_pairs_hook=unique_object)
        # Verify the service result before displaying external text or prices.
        if result != preview(raw, as_of):
            raise ClientError("服务结果与所选文件的离线预检不一致")
        return result
    except (ValueError, TypeError, RecursionError, OverflowError):
        raise ClientError("服务响应无效") from None


def display(result):
    print(f"合成日线  来源 {result['source']}  截止 {result['as_of']}")
    print("未复权收盘价（人民币元）")
    for row in result["rows"]:
        price = row["close"] if row["close"] is not None else "停牌（无价格）"
        print(f"{row['instrument_id']}  {row['trade_date']}  修订 {row['revision']}  {price}")
    if not result["rows"]:
        print("此时点没有可展示的有效日线")
    print(f"隔离 {len(result['quarantined'])} 条")
    for row in result["quarantined"]:
        print(f"{row['instrument_id']}  {row['trade_date']}  修订 {row['revision']}  "
              "质量标记 QUARANTINED，不回退旧价")


def main():
    parser = argparse.ArgumentParser(description="向本机服务提交合成日线 JSON，仅读预览")
    parser.add_argument("file", metavar="FILE", type=Path)
    parser.add_argument("--as-of", metavar="TIME", required=True, help="带时区的 ISO 时间")
    parser.add_argument("--port", required=True, type=int)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("端口范围为 1024..65535")
    token = preview_token()
    if token is None:
        parser.error("请设置有效的 QS_PREVIEW_TOKEN（至少 32 个 Bearer 字符）")
    try:
        utc(args.as_of)
    except (ValueError, OverflowError):
        parser.error("截止时间无效，请使用带时区的 ISO 时间")
    try:
        if args.file.is_symlink() or not args.file.is_file():
            parser.error("请选择普通文件")
        with args.file.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    except OSError:
        parser.error("无法读取所选文件")
    if len(raw) > MAX_BYTES:
        parser.error(f"文件超过 {MAX_BYTES} 字节")
    try:
        result = submit(args.port, token, raw, args.as_of)
    except (OSError, HTTPException):
        parser.error("本机预览服务连接失败，请检查端口和服务状态")
    except ClientError as exc:
        parser.error(str(exc))
    display(result)


if __name__ == "__main__":
    main()
