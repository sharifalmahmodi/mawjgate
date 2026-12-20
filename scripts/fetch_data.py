"""Fetch training data (no keys): IBTrACS since-1980 + GeoNames cities.

IBTrACS v04r01 is public domain (NOAA NCEI); GeoNames cities15000 is
CC BY 4.0. Usage: python3 scripts/fetch_data.py --data-dir /path
"""
import argparse
import os
import urllib.request
import zipfile

IBTRACS = ("https://www.ncei.noaa.gov/data/"
           "international-best-track-archive-for-climate-stewardship-ibtracs/"
           "v04r01/access/csv/ibtracs.since1980.list.v04r01.csv")
GEONAMES = "https://download.geonames.org/export/dump/cities15000.zip"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    args = ap.parse_args()
    os.makedirs(args.data_dir, exist_ok=True)
    dst = os.path.join(args.data_dir, "ibtracs.since1980.csv")
    print("downloading", IBTRACS)
    urllib.request.urlretrieve(IBTRACS, dst)
    zpath = os.path.join(args.data_dir, "cities15000.zip")
    print("downloading", GEONAMES)
    urllib.request.urlretrieve(GEONAMES, zpath)
    with zipfile.ZipFile(zpath) as zf:
        zf.extract("cities15000.txt", args.data_dir)
    print("done:", os.listdir(args.data_dir))


if __name__ == "__main__":
    main()
