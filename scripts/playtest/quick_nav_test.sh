#!/bin/bash
# Quick navigation test using netcat
# Usage: ./quick_nav_test.sh [host] [port]

HOST=${1:-localhost}
PORT=${2:-4000}

echo "=== Quick Navigation Test ==="
echo "Testing against $HOST:$PORT"
echo ""

# Create a test session file
TESTFILE=$(mktemp)

cat > $TESTFILE << 'EOF'
quicktest
quickpw1
quickpw1
QuickTester
look
north
look
south
look
south
look
north
look
east
look
west
look
west
look
east
look
quit
EOF

echo "Sending test commands..."
echo ""

# Run the test and capture output
nc -q 5 $HOST $PORT < $TESTFILE 2>/dev/null | while read line; do
    # Look for room titles
    if echo "$line" | grep -q "\[ .* \]"; then
        echo "ROOM: $line"
    fi
    # Look for "can't go" errors
    if echo "$line" | grep -qi "can't go"; then
        echo "ERROR: $line"
    fi
done

rm -f $TESTFILE

echo ""
echo "Test complete. Review room transitions above."
echo ""
echo "Expected sequence:"
echo "  1. Town Square (start)"
echo "  2. Town Square (after look)"
echo "  3. The Dusty Nugget Saloon (after north)"
echo "  4. Town Square (after south)"
echo "  5. Desert Road (after south)"
echo "  6. Town Square (after north)"
echo "  7. Henderson's Mercantile (after east)"
echo "  8. Town Square (after west)"
echo "  9. Murphy's Livery Stable (after west)"
echo " 10. Town Square (after east)"
