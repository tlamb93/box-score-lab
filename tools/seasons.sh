# The current season of each sport, by today's date (sourced by update.sh and build_one.sh).
Y=$(date +%Y); M=$(date +%-m)
FB=$(( M >= 8 ? Y : Y - 1 ))      # football: a season runs Aug-Jan
NBA=$(( M >= 10 ? Y + 1 : Y ))    # NBA: named by the year it ends
NHL=$(( M >= 9 ? Y + 1 : Y ))     # NHL: likewise
