#!/usr/bin/env python3
"""
Quick script to print all posts identified as jokes from the classification results CSV
"""
import csv
import sys
from datetime import datetime

def print_jokes_from_csv(csv_file):
    """Read CSV file and print all posts classified as jokes."""
    
    try:
        with open(csv_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            jokes = []
            total_posts = 0
            
            for row in reader:
                total_posts += 1
                if row.get('is_joke', '').lower() == 'true':
                    jokes.append({
                        'id': row.get('id', ''),
                        'text': row.get('text', ''),
                        'processing_time': row.get('processing_time_ms', ''),
                        'timestamp': row.get('timestamp', '')
                    })
            
            print(f"JOKES FOUND IN {csv_file}")
            print("=" * 80)
            print(f"Total posts processed: {total_posts}")
            print(f"Posts classified as jokes: {len(jokes)}")
            print(f"Joke rate: {len(jokes)/total_posts*100:.1f}%" if total_posts > 0 else "Joke rate: 0%")
            print()
            
            if jokes:
                print("POSTS CLASSIFIED AS JOKES:")
                print("=" * 80)
                
                for i, joke in enumerate(jokes):
                    # Clean up text for display
                    text = joke['text'].replace('\n', ' ').replace('\r', ' ')
                    
                    print(f"\n#{i+1:3d} - Post ID: {joke['id']}")
                    if joke['processing_time']:
                        print(f"      Processing time: {float(joke['processing_time']):.0f}ms")
                    print(f"      Text: {text}")
                    
                    # Add separator for readability
                    if len(text) > 100:
                        print("      " + "-" * 60)
            else:
                print("No jokes found in the results.")
                
    except FileNotFoundError:
        print(f"ERROR: File '{csv_file}' not found!")
        print("Make sure the classification results CSV file exists.")
    except Exception as e:
        print(f"ERROR reading file: {e}")

def main():
    if len(sys.argv) != 2:
        print("Usage: python3 print_jokes.py <results_csv_file>")
        print()
        print("Example:")
        print("  python3 print_jokes.py joke_classification_results_20250907_000953.csv")
        
        # Try to find the most recent results file
        import glob
        csv_files = glob.glob("joke_classification_results_*.csv")
        if csv_files:
            csv_files.sort(reverse=True)  # Most recent first
            print(f"\nFound these result files:")
            for f in csv_files[:5]:  # Show up to 5 most recent
                print(f"  {f}")
            print(f"\nTry: python3 print_jokes.py {csv_files[0]}")
        
        sys.exit(1)
    
    csv_file = sys.argv[1]
    print_jokes_from_csv(csv_file)

if __name__ == "__main__":
    main()
