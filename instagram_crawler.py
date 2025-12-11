import instaloader
import pandas as pd
import os
from datetime import datetime

def crawl_instagram(target_profile, max_posts=50):
    print(f"Starting crawl for Instagram profile: {target_profile}")
    
    # Initialize Instaloader
    L = instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=False,
        save_metadata=False,
        compress_json=False
    )

    posts_data = []
    
    try:
        profile = instaloader.Profile.from_username(L.context, target_profile)
        
        count = 0
        for post in profile.get_posts():
            if count >= max_posts:
                break
                
            post_info = {
                'source': 'Instagram',
                'id': post.shortcode,
                'username': post.owner_username,
                'date': post.date_local.strftime('%Y-%m-%d %H:%M:%S'),
                'likes': post.likes,
                'comments_count': post.comments,
                'caption': post.caption,
                'url': f"https://www.instagram.com/p/{post.shortcode}/",
                'is_video': post.is_video
            }
            posts_data.append(post_info)
            count += 1
            print(f"Scraped post {count}/{max_posts}: {post.shortcode}")
            
    except Exception as e:
        print(f"Error crawling Instagram: {str(e)}")
        print("Note: Instagram is strict with public crawling. Login might be required for better results.")

    if posts_data:
        df = pd.DataFrame(posts_data)
        filename = f"instagram_{target_profile}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        df.to_csv(filename, index=False, encoding='utf-8')
        print(f"Data saved to {filename}")
        return filename
    else:
        print("No data collected.")
        return None

if __name__ == "__main__":
    target = input("Enter Instagram username/profile to crawl: ")
    crawl_instagram(target)
