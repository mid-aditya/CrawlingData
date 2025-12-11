from facebook_scraper import get_posts
import pandas as pd
from datetime import datetime

def crawl_facebook(target_page, pages=2):
    print(f"Starting crawl for Facebook page: {target_page}")
    
    posts_data = []
    
    try:
        # get_posts is a generator
        for post in get_posts(target_page, pages=pages):
            post_info = {
                'source': 'Facebook',
                'id': post.get('post_id'),
                'date': post.get('time'),
                'text': post.get('text'),
                'likes': post.get('likes'),
                'comments_count': post.get('comments'),
                'shares': post.get('shares'),
                'url': post.get('post_url'),
                'image': post.get('image'),
                'link': post.get('link')
            }
            posts_data.append(post_info)
            print(f"Scraped post: {post.get('post_id')}")
            
    except Exception as e:
        print(f"Error crawling Facebook: {str(e)}")
        print("Note: Ensure the page is public and accessible without login.")

    if posts_data:
        df = pd.DataFrame(posts_data)
        filename = f"facebook_{target_page}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        df.to_csv(filename, index=False, encoding='utf-8')
        print(f"Data saved to {filename}")
        return filename
    else:
        print("No data collected.")
        return None

if __name__ == "__main__":
    target = input("Enter Facebook Page ID or Name (e.g., 'nintendo'): ")
    crawl_facebook(target)
