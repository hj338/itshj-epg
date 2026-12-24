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
    """Parse common XMLTV timestamps, including compact and colonized offsets."""
    import re
    from datetime import datetime, timedelta, timezone

    s = (value or "").strip()
    # XMLTV commonly uses YYYYMMDDhhmmss +0530. Also accept Z, +05:30,
    # missing timezone (treated as UTC), and optional fractional seconds.
    m = re.fullmatch(r"(\d{14})(?:\.(\d+))?\s*(Z|[+-]\d{2}:?\d{2})?", s)
    if not m:
        return None
    base, fraction, zone = m.groups()
    try:
        dt = datetime.strptime(base, "%Y%m%d%H%M%S")
        if fraction:
            dt = dt.replace(microsecond=int((fraction + "000000")[:6]))
        if not zone or zone == "Z":
            tz = timezone.utc
        else:
            compact = zone.replace(":", "")
            sign = 1 if compact[0] == "+" else -1
            hours, minutes = int(compact[1:3]), int(compact[3:5])
            if hours > 23 or minutes > 59:
                return None
            tz = timezone(sign * timedelta(hours=hours, minutes=minutes))
        return dt.replace(tzinfo=tz).astimezone(timezone.utc)
    except (ValueError, OverflowError):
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
                    raw_programmes = matched_programmes = valid_times = in_window = 0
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
                                channel_count += 1
                                local_channels += 1
                            # Remove only this completed top-level element. Clearing the whole
                            # root while iterparsing can discard siblings not yet processed.
                            root.remove(elem)
                        elif tag == "programme":
                            raw_programmes += 1
                            cid = (elem.attrib.get("channel") or "").strip()
                            if cid in local_owned:
                                matched_programmes += 1
                                start_time = xmltv_time(elem.attrib.get("start", ""))
                                stop_time = xmltv_time(elem.attrib.get("stop", ""))
                                if start_time and stop_time and stop_time > start_time:
                                    valid_times += 1
                                    if stop_time > now and start_time < cutoff:
                                        pr_out.write(ET.tostring(elem, encoding="utf-8"))
                                        pr_out.write(b"\n")
                                        programme_count += 1
                                        local_programmes += 1
                                        in_window += 1
                            root.remove(elem)
                stats.append((provider, local_channels, local_programmes))
                print(
                    f"{provider}: {local_channels} new channels, {local_programmes} programmes "
                    f"(raw={raw_programmes}, channel-matched={matched_programmes}, "
                    f"valid-times={valid_times}, within-7-days={in_window})",
                    flush=True,
                )
                if local_channels == 0 or local_programmes == 0:
                    raise RuntimeError(
                        f"{provider} feed has no usable programmes. Diagnostics: "
                        f"raw={raw_programmes}, channel-matched={matched_programmes}, "
                        f"valid-times={valid_times}, within-7-days={in_window}. "
                        "Refusing to publish a potentially incomplete guide."
                    )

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
