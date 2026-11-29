import spotipy
from spotipy.oauth2 import SpotifyOAuth
from collections import defaultdict
import requests
import random
import csv

# ==========================
# SPOTIFY APP CREDENTIALS
# ==========================
CLIENT_ID = "xxxxx"                                     # rewrite to your own Client ID
CLIENT_SECRET = "xxxxx"                                 # rewrite to your own Client Secret
REDIRECT_URI = "http://127.0.0.1:8000/callback"         # rewrite to your own Redirect URI

# ==========================
# PLAYLIST SETTINGS
# ==========================
SOURCE_PLAYLIST_ID = "abcde"                          # rewrite with the playlist ID you want to sort
NEW_PLAYLIST_NAME = "abcde_NEW"                       # rewrite to how the new playlist should be named

SCOPES = (
    "playlist-read-private "
    "playlist-read-collaborative "
    "playlist-modify-private "
    "playlist-modify-public"
)

# ==========================
# AUTH
# ==========================

sp = spotipy.Spotify(
    auth_manager=SpotifyOAuth(
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT_URI,
        scope=SCOPES,
        open_browser=True,
        cache_path=".spotify_cache"
    )
)

user_id = sp.current_user()["id"]

# ==========================
# LOAD PLAYLIST TRACKS
# ==========================

def load_all_tracks(playlist_id):
    tracks = []
    results = sp.playlist_items(playlist_id, limit=50)
    tracks.extend(results["items"])

    while results["next"]:
        results = sp.next(results)
        tracks.extend(results["items"])

    clean = []
    for item in tracks:
        t = item.get("item")
        if t and t.get("id"):
            clean.append(t)
    return clean
    
# ==========================
# EXPORT ARTIST TRACK COUNTS
# ==========================

def save_artist_counts_csv(tracks, filename="artist_track_counts.csv"):
    artist_counts = Counter()

    # Count tracks by their first (primary) artist
    for track in tracks:
        artists = track.get("artists", [])

        if artists:
            artist_name = artists[0]["name"]
            artist_counts[artist_name] += 1

    # Save one row per unique artist, sorted by track count
    with open(filename, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)

        writer.writerow(["artist", "number_of_songs"])

        for artist, count in sorted(
            artist_counts.items(),
            key=lambda item: (-item[1], item[0].casefold())
        ):
            writer.writerow([artist, count])

    print(f"Saved {len(artist_counts)} unique artists to {filename}")

# ==========================
# SORT BY RELEASE DATE OR POPULARITY
# ==========================

def sort_by_release_date(tracks):
    def get_date(t):
        return t.get("album", {}).get("release_date", "0000")
    return sorted(tracks, key=lambda t: get_date(t))
    
def sort_by_popularity(tracks):
    return sorted(tracks, key=lambda t: t.get("popularity", 0))


# ==========================
# RANDOMIZE SINGLE SONGS
# ==========================

def rebalance_single_artist_tracks(shuffled, rng):
    from collections import defaultdict

    def get_artist(track):
        return track["artists"][0]["name"]

    def get_year(track):
        release_date = str(
            (track.get("album") or {}).get("release_date") or ""
        )

        if len(release_date) >= 4 and release_date[:4].isdigit():
            return int(release_date[:4])

        # Missing or invalid release dates are treated as oldest.
        return 0

    # 1. Count tracks per artist.
    artist_counts = defaultdict(int)

    for track in shuffled:
        artist_counts[get_artist(track)] += 1

    # 2. Collect only tracks belonging to artists with 1 or 2 songs.
    eligible_positions = []
    eligible_tracks = []

    for position, track in enumerate(shuffled):
        if artist_counts[get_artist(track)] in (1, 2):
            eligible_positions.append(position)
            eligible_tracks.append(track)

    total = len(eligible_tracks)

    if total < 2:
        return shuffled

    # 3. Sort all eligible songs chronologically.
    # Python's stable sort preserves the existing randomized order
    # among songs with the same release year.
    chronological = sorted(eligible_tracks, key=get_year)

    # 4. Divide the songs into 5 equal-sized chronological batches.
    # Each batch contains floor(total / 5) or ceil(total / 5) songs.
    # For 100 songs, each batch contains exactly 20.
    eras = [[] for _ in range(5)]

    for rank, track in enumerate(chronological):
        era = min(4, rank * 5 // total)
        eras[era].append(track)

    # 5. Randomize the order of songs within each era.
    for era_tracks in eras:
        rng.shuffle(era_tracks)

    remaining = [len(era_tracks) for era_tracks in eras]
    ordered_tracks = []
    previous_era = None


    # 6. Build independently randomized five-era rounds.
    from itertools import permutations

    # Generate all valid five-era cycles.
    # Every consecutive era, including the cycle's end-to-start,
    # must differ by at least 2.
    cycle_options = [
        cycle
        for cycle in permutations(range(5))
        if all(
            abs(cycle[i] - cycle[(i + 1) % 5]) >= 2
            for i in range(5)
        )
    ]

    def find_suffix(counts, previous, rng):
        """
        Arrange leftover tracks after the complete rounds.
        Every consecutive era must differ by at least 2.
        Uses backtracking to find a valid arrangement.
        """
        counts = counts[:]

        def search(previous_era):
            if sum(counts) == 0:
                return []

            candidates = [
                era
                for era, count in enumerate(counts)
                if count > 0
                and (
                    previous_era is None
                    or abs(era - previous_era) >= 2
                )
            ]

            rng.shuffle(candidates)

            for era in candidates:
                counts[era] -= 1

                result = search(era)

                if result is not None:
                    return [era] + result

                counts[era] += 1

            return None

        return search(previous)

    # Number of complete rounds.
    # Each round consumes exactly one song from every era.
    full_rounds = min(remaining)

    # Any remaining tracks will be handled separately at the end.
    suffix_counts = [
        count - full_rounds
        for count in remaining
    ]

    era_sequence = []
    previous_era = None
    previous_cycle = None
    suffix_sequence = []

    # Generate each round independently.
    for round_index in range(full_rounds):

        # Only cycles whose starting era is sufficiently far
        # from the previous round's ending era are permitted.
        valid_cycles = [
            cycle
            for cycle in cycle_options
            if (
                previous_era is None
                or abs(cycle[0] - previous_era) >= 2
            )
        ]

        # On the final complete round, also ensure that the
        # leftover tracks can be arranged successfully afterward.
        suffix_by_cycle = {}

        if round_index == full_rounds - 1:
            for cycle in valid_cycles:
                suffix = find_suffix(
                    suffix_counts,
                    cycle[-1],
                    rng
                )

                if suffix is not None:
                    suffix_by_cycle[cycle] = suffix

            valid_cycles = list(suffix_by_cycle.keys())

        # Avoid repeating the exact same pattern in consecutive
        # rounds whenever another valid pattern is available.
        if len(valid_cycles) > 1 and previous_cycle is not None:
            different_cycles = [
                cycle
                for cycle in valid_cycles
                if cycle != previous_cycle
            ]

            if different_cycles:
                valid_cycles = different_cycles

        if not valid_cycles:
            raise RuntimeError(
                f"No valid cycle for round {round_index + 1}. "
                f"Previous era: {previous_era}, "
                f"Remaining: {remaining}"
            )

        # Randomly select a new cycle for this round.
        selected_cycle = rng.choice(valid_cycles)

        era_sequence.extend(selected_cycle)

        previous_era = selected_cycle[-1]
        previous_cycle = selected_cycle

        # Remember the valid finishing sequence, if this
        # was the last complete round.
        if round_index == full_rounds - 1:
            suffix_sequence = suffix_by_cycle[selected_cycle]

    # If there were no complete rounds, arrange all songs
    # directly using the same spacing rule.
    if full_rounds == 0:
        suffix_sequence = find_suffix(
            suffix_counts,
            None,
            rng
        )

        if suffix_sequence is None:
            raise RuntimeError(
                f"Could not arrange remaining eras: {remaining}"
            )

    # Append any leftover tracks.
    era_sequence.extend(suffix_sequence)

    # Extract the actual songs in the generated era order.
    for era in era_sequence:
        ordered_tracks.append(eras[era].pop())


    # 7. Replace only eligible positions.
    # Tracks by artists with 3+ songs remain in their original positions.
    for position, track in zip(eligible_positions, ordered_tracks):
        shuffled[position] = track

    return shuffled

# ==========================
# PROPORTIONAL ARTIST SEPARATION
# ==========================

def artist_separation_final(tracks):
    from collections import defaultdict

    # 1. Group by artist
    groups = defaultdict(list)
    for t in tracks:
        artist = t["artists"][0]["name"]
        groups[artist].append(t)

    total = len(tracks)

    # 2. Sort artists by track count (descending)
    artists = sorted(groups.keys(), key=lambda a: len(groups[a]), reverse=True)

    # 3. Prepare empty playlist
    result = [None] * total

    # 4. Place artists one-by-one
    for artist in artists:
        artist_tracks = groups[artist]
        c = len(artist_tracks)

        # 4a. Remaining empty positions
        empty_positions = [i for i, v in enumerate(result) if v is None]
        m = len(empty_positions)

        # 4b. Fractional spacing targets
        # (i + 0.5) ensures centered spacing
        targets = [(i + 0.5) * m / c for i in range(c)]

        # 4c. Map each target to nearest unused empty slot index
        used = set()
        ideal_positions = []
        for t in targets:
            # find nearest free index in empty_positions
            best = min(
                (i for i in range(m) if i not in used),
                key=lambda x: abs(x - t)
            )
            used.add(best)
            ideal_positions.append(best)

        # 4d. Place tracks
        for pos, track in zip(ideal_positions, artist_tracks):
            real_pos = empty_positions[pos]
            result[real_pos] = track

    return result


def randomize_tracks(tracks, seed=None, max_attempts=100):
    from collections import defaultdict
    import random

    def get_date(t):
        return t.get("album", {}).get("release_date", "0000")

    if seed is not None:
        random.seed(seed)

    # 1) Global shuffle
    shuffled = tracks[:]
    random.shuffle(shuffled)

    # 2) Map artist -> positions in shuffled list
    artist_positions = defaultdict(list)
    for idx, t in enumerate(shuffled):
        artist = t["artists"][0]["name"]
        artist_positions[artist].append(idx)

    # --- BAD SEQUENCE CHECKERS ---

    # A) ascending/descending chronological order
    def is_monotonic_order(dates):
        if len(dates) < 3:
            return False
        ascending = all(dates[i] <= dates[i+1] for i in range(len(dates)-1))
        descending = all(dates[i] >= dates[i+1] for i in range(len(dates)-1))
        return ascending or descending

    # B) repetition checker (double, triple, quadruple, quintuple)
    def is_bad_repetition(dates, repetition_limit):
        if len(dates) < repetition_limit:
            return False
        for i in range(len(dates) - repetition_limit + 1):
            if all(dates[i] == dates[i + j] for j in range(repetition_limit)):
                return True
        return False

    # 4) Process each artist
    for artist, positions in artist_positions.items():
        if len(positions) < 3:
            continue

        current_tracks = [shuffled[i] for i in positions]
        dates = [get_date(t) for t in current_tracks]

        # repetition limits to try in phases
        repetition_limits = [2, 3, 4, 5]

        # check if ANY bad pattern exists
        bad_pattern_exists = (
            is_monotonic_order(dates) or
            any(is_bad_repetition(dates, r) for r in repetition_limits)
        )

        if not bad_pattern_exists:
            continue

        # fallback permutation if all attempts fail
        final_perm = current_tracks[:]
        success = False

        # --- PHASES ---
        # 1) avoid double repetition
        # 2) avoid triple repetition
        # 3) avoid quadruple repetition
        # 4) avoid quintuple repetition
        # also avoid monotonic ascending/descending in ALL phases
        for limit in repetition_limits:
            attempts = 0
            while attempts < max_attempts and not success:
                attempts += 1

                perm = current_tracks[:]
                random.shuffle(perm)
                perm_dates = [get_date(t) for t in perm]

                # must avoid BOTH monotonic order AND repetition
                if (
                    not is_monotonic_order(perm_dates) and
                    not is_bad_repetition(perm_dates, limit)
                ):
                    # success → apply permutation
                    for pos, new_track in zip(positions, perm):
                        shuffled[pos] = new_track
                    final_perm = perm
                    success = True
                    break

            if success:
                break

        # --- FALLBACK ---
        # If all max_attempts fail → keep final_perm
        if not success:
            for pos, new_track in zip(positions, final_perm):
                shuffled[pos] = new_track

    # Balance only the single-track artists.
    # Multi-track artists retain their existing track positions.
    shuffled = rebalance_single_artist_tracks(shuffled, random)

    return shuffled


# ==========================
# MAIN LOGIC
# ==========================

print("Loading playlist...")
tracks = load_all_tracks(SOURCE_PLAYLIST_ID)

# Export artist counts immediately after loading
# save_artist_counts_csv(tracks)

print(f"Loaded {len(tracks)} tracks. Sorting...")
#sorted_by_date = sort_by_release_date(tracks)             # uncomment
#sorted_by_date = sort_by_popularity(tracks)               # uncomment
sorted_by_date = randomize_tracks(tracks)                  # uncomment


print("Applying proportional artist separation...")
final_sorted = artist_separation_final(sorted_by_date)

track_ids = [t["id"] for t in final_sorted]

#####
token = sp.auth_manager.get_access_token(as_dict=False)

url = "https://api.spotify.com/v1/me/playlists"

headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json"
}

data = {
    "name": NEW_PLAYLIST_NAME,
    "description": "artist separation",
    "public": False
}
print("Creating new playlist...")

response = requests.post(url, headers=headers, json=data)
response.raise_for_status()

new_playlist = response.json()
print(new_playlist["id"])
#####

new_id = new_playlist["id"]

print("Adding tracks...")
for i in range(0, len(track_ids), 100):
    sp.playlist_add_items(new_id, track_ids[i:i+100])

print("Done!")
print("New playlist ID:", new_id)
