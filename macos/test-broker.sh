#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
sh macos/build-broker.sh
swiftc -module-cache-path build/swift-cache \
    macos/ApprovalBroker/Operation.swift macos/ApprovalBrokerTests/ApprovalBrokerTests.swift \
    -o build/approval-broker-tests
build/approval-broker-tests
