#!/bin/sh
set -eu
cd /app
umask 022
tar xf /tests/fixtures.tar
chmod -R a+rX tests
chmod 700 /tests
python -I /tests/verify.py
