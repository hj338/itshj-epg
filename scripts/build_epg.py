#!/usr/bin/env python3
"""Merge public Indian XMLTV feeds into one rolling 7-day XMLTV guide."""
from __future__ import annotations
import gzip, os, tempfile, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

SOURCES = [
    ("JioTV", "https://raw.githubusercontent.com/DebugDyno/epg-guides/main/guides/jiotv.com.xml.gz"),
    ("Tata Play", "https://raw.githubusercontent.com/DebugDyno/epg-guides/main/guides/tataplay.com.xml.gz"),
    ("Airtel Xstream", "https://raw.githubusercontent.com/DebugDyno/epg-guides/main/guides/airtelxstream.in.xml.gz"),
    ("DishTV", "https://raw.githubusercontent.com/DebugDyno/epg-guides/main/guides/dishtv.in.xml.gz"),
    ("ZEE5", "https://raw.githubusercontent.com/DebugDyno/epg-guides/main/guides/zee5.com.xml.gz"),
]
DAYS = 7
USER_AGENT = "itshj-epg-builder/1.0 (+https://github.com/hj338/itshj-epg)"

def download(url: str, path: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=240) as response, path.open("wb") as out:
        while True:
            block = response.read(1024 * 1024)
            if not block: break
            out.write(block)

def xmltv_time(value: str):
    # XMLTV timestamps normally start YYYYMMDDhhmmss followed by an optional timezone.
    s = (value or "").strip()
    if len(s) < 14 or not s[:14].isdigit(): return None
    try:
        dt = datetime.strptime(s[:14], "%Y%m%d%H%M%S")
        rest = s[14:].strip()
        if rest in ("+0000", "-0000", ""):
            return dt.replace(tzinfo=timezone.utc)
        if len(rest) == 5 and rest[0] in "+-" and rest[1:].isdigit():
            sign = 1 if rest[0] == "+" else -1
            offset = timedelta(hours=int(rest[1:3]), minutes=int(rest[3:5])) * sign
            return dt.replace(tzinfo=timezone(offset)).astimezone(timezone.utc)
        return dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None

def main():
    now = datetime.now(timezone.utc).replace(microsecond=0)
    cutoff = now + timedelta(days=DAYS)
    dist = Path("dist"); dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        channels_bin, programmes_bin = temp / "channels.bin", temp / "programmes.bin"
        owners: dict[str, str] = {}
        channel_count = 0
        programme_count = 0
        stats = []
        with channels_bin.open("wb") as ch_out, programmes_bin.open("wb") as pr_out:
            for provider, url in SOURCES:
                gz_path = temp / (provider.replace(" ", "_") + ".xml.gz")
                print(f"Fetching {provider}…", flush=True)
                download(url, gz_path)
                local_owned = set()
                local_channels = local_programmes = 0
                with gzip.open(gz_path, "rb") as stream:
                    context = ET.iterparse(stream, events=("start", "end"))
                    _, root = next(context)
                    for event, elem in context:
                        if event != "end":
                            continue
                        tag = elem.tag.rsplit("}", 1)[-1]
                        if tag == "channel":
                            cid = (elem.attrib.get("id") or "").strip()
                            if cid and cid not in owners:
                                owners[cid] = provider
                                local_owned.add(cid)
                                ch_out.write(ET.tostring(elem, encoding="utf-8"))
                                ch_out.write(b"\n")
                                channel_count += 1; local_channels += 1
                            elem.clear(); root.clear()
                        elif tag == "programme":
                            cid = (elem.attrib.get("channel") or "").strip()
                            # First provider that defines a channel ID owns that ID. This prevents
                            # conflicting schedules from later providers overwriting it.
                            if cid in local_owned:
                                start = xmltv_time(elem.attrib.get("start", ""))
                                stop = xmltv_time(elem.attrib.get("stop", ""))
                                if start and stop and stop > now and start < cutoff:
                                    pr_out.write(ET.tostring(elem, encoding="utf-8"))
                                    pr_out.write(b"\n")
                                    programme_count += 1; local_programmes += 1
                            elem.clear(); root.clear()
                stats.append((provider, local_channels, local_programmes))
                print(f"{provider}: {local_channels} new channels, {local_programmes} programmes", flush=True)
                if local_channels == 0 or local_programmes == 0:
                    raise RuntimeError(f"{provider} feed had no usable data; refusing to publish a potentially incomplete guide")

        if channel_count == 0 or programme_count == 0:
            raise RuntimeError("Combined EPG is empty; refusing to publish")
        xml_path = dist / "epg.xml"
        with xml_path.open("wb") as out:
            out.write(b'<?xml version="1.0" encoding="UTF-8"?>\n')
            out.write(b'<tv generator-info-name="itshj India EPG" generator-info-url="https://github.com/hj338/itshj-epg">\n')
            for p in (channels_bin, programmes_bin):
                with p.open("rb") as src:
                    while True:
                        b = src.read(1024 * 1024)
                        if not b: break
                        out.write(b)
            out.write(b'</tv>\n')
        # Parse the complete final XML before publishing either representation.
        for _, elem in ET.iterparse(xml_path, events=("end",)):
            elem.clear()
        with xml_path.open("rb") as src, gzip.open(dist / "epg.xml.gz", "wb", compresslevel=6) as dst:
            while True:
                b = src.read(1024 * 1024)
                if not b: break
                dst.write(b)
        (dist / "build-info.txt").write_text(
            f"Build UTC: {now.isoformat()}\nWindow: {now.isoformat()} to {cutoff.isoformat()}\n"
            f"Unique channel IDs: {channel_count}\nProgrammes: {programme_count}\n" +
            "\n".join(f"{p}: {c} channels, {n} programmes" for p,c,n in stats) + "\n",
            encoding="utf-8")
        print(f"SUCCESS: {channel_count} channels, {programme_count} programmes", flush=True)

if __name__ == "__main__":
    main()
