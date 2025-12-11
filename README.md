# Social Media Crawlers

This project contains Python scripts to crawl data from Instagram and Facebook.

## Prerequisites

Install dependencies:
```bash
pip install -r requirements.txt
```

## Usage

### Instagram Crawler
Crawls public profile data (posts, captions, likes).

Run:
```bash
python instagram_crawler.py
```
Enter the target username when prompted.

### Facebook Crawler
Crawls public page posts.

Run:
```bash
python facebook_crawler.py
```
Enter the target page ID or name when prompted.

## Important Notes

- **Rate Limits**: Both platforms have strict rate limits. Do not use aggressively.
- **Login**: `instaloader` supports login for better access, but this script uses public access by default.
- **Data**: Data is saved to CSV files in the current directory.
