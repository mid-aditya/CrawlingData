from flask import Flask, render_template, jsonify, request
import os
import glob
import pandas as pd
from instagram_crawler import crawl_instagram
from facebook_crawler import crawl_facebook

app = Flask(__name__)

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/api/crawl', methods=['POST'])
def run_crawl():
    data = request.json
    platform = data.get('platform')
    target = data.get('target')
    
    if not target:
        return jsonify({'status': 'error', 'message': 'Target profile/page is required'}), 400
        
    try:
        filename = None
        if platform == 'instagram':
            filename = crawl_instagram(target)
        elif platform == 'facebook':
            filename = crawl_facebook(target)
        else:
            return jsonify({'status': 'error', 'message': 'Invalid platform'}), 400
            
        if filename:
            return jsonify({'status': 'success', 'message': 'Crawl completed', 'file': filename})
        else:
            return jsonify({'status': 'error', 'message': 'No data collected'}), 500
            
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/files')
def list_files():
    # List all CSV files in current directory
    files = glob.glob('*.csv')
    files.sort(key=os.path.getmtime, reverse=True)
    return jsonify(files)

@app.route('/api/data/<filename>')
def get_data(filename):
    try:
        df = pd.read_csv(filename)
        # Convert NaN to None for JSON serialization
        df = df.where(pd.notnull(df), None)
        return jsonify({
            'columns': df.columns.tolist(),
            'rows': df.to_dict(orient='records')
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 404

if __name__ == '__main__':
    app.run(debug=True)
