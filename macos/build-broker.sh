#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p build/swift-cache
swiftc -module-cache-path build/swift-cache \
    macos/ApprovalBroker/Operation.swift macos/ApprovalBroker/ApprovalBroker.swift \
    -o build/approval-broker
