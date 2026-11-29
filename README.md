Python script for Spotify playlist sorting which was created with the help of AI.

First, specify your own credentials and the playlist you want to sort at the top of the script (commented section) and then run it.

## How it works:  
This will shuffle your existing playlist and creates a new one with the maximum artist separation so the songs from the same artist will be played as far apart from each other as possible. Example:

Playlist contains 1 000 songs:  
Artist A has 50 songs in it,  
Artist B has 40 songs in it,  
Artist C has 5 songs in it,  
etc.,  
Artist N-Z has each 1 song in it.

Total number of all songs gets divided by number of songs from one artist and those are then placed roughly equaly between each other, so song from artist A will be in the playlist every ~20th position (1 000 / 50 = 20), song from Artist C will be there every ~200th position (1 000 / 5 = 200) etc. This way the artist separation in the playlist is maximized.

Songs from artists with 3+ songs are randomized until not matching any of the following criteria: from oldest, from newest, two (if not possible then three; if not possible then four; if not possible then five) songs from one album in a row.

Songs from artists with 1 or 2 songs are combined and split into 5 equal "buckets" grouped by release date which are randomized so each consecutive song is at least 2 buckets away mixing old/new songs throughout the playlist.
