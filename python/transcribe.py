import sys
import os
import whisper
import argparse

def create_srt(segments, srt_path, max_words=0, highlight_color=None):
    def format_time(seconds):
        total_ms = max(0, round(seconds * 1000))
        hours, rem = divmod(total_ms, 3600_000)
        minutes, rem = divmod(rem, 60_000)
        secs, mills = divmod(rem, 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{mills:03d}"

    entries = []

    for segment in segments:
        if 'words' not in segment:
            entries.append({
                'start': float(segment['start']),
                'end': float(segment['end']),
                'text': segment['text'].strip(),
            })
            continue

        words = segment['words']

        # Chunk words based on max_words
        chunks = []
        if max_words > 0:
            for i in range(0, len(words), max_words):
                chunks.append(words[i:i + max_words])
        else:
            chunks = [words]

        for chunk in chunks:
            if not chunk:
                continue

            if highlight_color:
                # Output a separate SRT block for every word in the chunk
                for i, target_word in enumerate(chunk):
                    line_parts = []
                    for j, w in enumerate(chunk):
                        word_text = w['word'].strip()
                        if j == i:
                            line_parts.append(f'<font color="{highlight_color}">{word_text}</font>')
                        else:
                            line_parts.append(word_text)

                    entries.append({
                        'start': float(target_word['start']),
                        'end': float(target_word['end']),
                        'text': " ".join(line_parts),
                    })
            else:
                entries.append({
                    'start': float(chunk[0]['start']),
                    'end': float(chunk[-1]['end']),
                    'text': " ".join(w['word'].strip() for w in chunk),
                })

    # Split blocks that share the same or inverted start timestamp
    i = 0
    while i < len(entries):
        entries[i]['end'] = max(entries[i]['end'], entries[i]['start'])
        j = i + 1
        while j < len(entries) and entries[j]['start'] <= entries[i]['start']:
            entries[j]['end'] = max(entries[j]['end'], entries[j]['start'])
            j += 1

        if j - i > 1:
            span_start = entries[i]['start']
            span_end = max(e['end'] for e in entries[i:j])
            if span_end <= span_start:
                span_end = span_start + 0.2 * (j - i)
            step = (span_end - span_start) / (j - i)
            for k in range(i, j):
                entries[k]['start'] = span_start + (k - i) * step
                entries[k]['end'] = span_start + (k - i + 1) * step
        i = j

    # Trim overlapping end timestamps so Premiere never stacks simultaneous captions
    for i in range(len(entries) - 1):
        if entries[i]['end'] > entries[i + 1]['start']:
            entries[i]['end'] = entries[i + 1]['start']
        if entries[i]['end'] <= entries[i]['start']:
            entries[i]['end'] = entries[i]['start'] + 0.04
            if entries[i + 1]['start'] < entries[i]['end']:
                entries[i + 1]['start'] = entries[i]['end']
                entries[i + 1]['end'] = max(entries[i + 1]['end'], entries[i + 1]['start'] + 0.04)

    with open(srt_path, 'w', encoding='utf-8') as f:
        for idx, entry in enumerate(entries, start=1):
            start = format_time(entry['start'])
            end = format_time(entry['end'])
            f.write(f"{idx}\n{start} --> {end}\n{entry['text']}\n\n")

def main():
    parser = argparse.ArgumentParser(description="Transcribe audio using Whisper")
    parser.add_argument("audio_path", help="Path to the audio file")
    parser.add_argument("--model", default="base", help="Whisper model to use")
    parser.add_argument("--language", default=None, help="Language code")
    parser.add_argument("--max-words", type=int, default=0, help="Max words per subtitle line")
    parser.add_argument("--highlight-color", default=None, help="Hex color code for word highlighting")
    args = parser.parse_args()

    audio_path = args.audio_path
    if not os.path.exists(audio_path):
        print(f"Error: Audio file not found at {audio_path}")
        sys.exit(1)

    srt_path = os.path.splitext(audio_path)[0] + ".srt"

    try:
        print(f"Loading Whisper model '{args.model}'...")
        model = whisper.load_model(args.model)
        
        print("Transcribing...")
        transcribe_args = {"fp16": False, "condition_on_previous_text": False} # fp16 false avoids warnings on CPU
        if args.language:
            transcribe_args["language"] = args.language
            
        if args.max_words > 0 or args.highlight_color:
            transcribe_args["word_timestamps"] = True
            
        result = model.transcribe(audio_path, **transcribe_args)
        
        print("Generating SRT file...")
        create_srt(result['segments'], srt_path, args.max_words, args.highlight_color)
        
        print(f"Success: {srt_path}")
        sys.exit(0)
        
    except Exception as e:
        print(f"Error: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    main()
