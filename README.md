📰 News-Aggregator — Automated News Scraping, Analysis & Social Media Publisher

An end-to-end automated news aggregation and content distribution pipeline that crawls top global news outlets (BBC, Reuters, The Guardian), performs structured news analysis, generates ready-to-publish social media posts (tweets), and serves everything through an interactive web interface (index.html + Python backend).

🚀 Quick Start (Web Dashboard & Pipeline)

1. Clone & Install Dependencies

git clone https://github.com/RishithaRumandla24/News-Aggregator.git
cd News-Aggregator
pip install -r requirements.txt


Note: Ensure standard web scraping, NLP/LLM, and web framework packages are installed (e.g., flask / fastapi, requests, beautifulsoup4, tweepy).

2. Launch the Web Interface

Start the main web application server:

python app.py


(Alternative application versions app1.py and app2.py are also included in the repository for testing and extended endpoints.)

Open your default browser and navigate to your local server URL (typically http://127.0.0.1:5000 or http://127.0.0.1:8000) to view the dashboard powered by index.html.

⚙️ End-to-End Automation Pipeline (CLI Workflow)

You can run the full pipeline automatically or execute individual modules step-by-step from the terminal:

Option A: Run the Master Pipeline

python main.py


Option B: Run Individual Stages

Crawl & Scrape News Articles (crawler_code.py):

python crawler_code.py


Scrapes news articles and metadata from major sources (BBC, Reuters, The Guardian).

Outputs structured datasets into bbc_improved_data.json, bbc_reuters_guardian_analysis.json, and robust_news_analysis_fixed.json.

Generate Social Media Summaries (tweet_generator.py):

python tweet_generator.py


Processes the analyzed news JSON data to craft concise, engaging tweet summaries.

Saves the generated posts to generated_tweets.json.

Automated Social Posting (posting.py):

python posting.py


Reads curated content from generated_tweets.json and automatically publishes updates to connected social media accounts.

📁 Project Structure & File Overview

app.py / app1.py / app2.py — Backend web server scripts serving aggregated news data and API endpoints.

index.html — Frontend web dashboard UI for browsing aggregated news, analysis, and generated tweets.

main.py — Master orchestrator script to run the aggregation, generation, and posting workflow.

crawler_code.py — Web scraper and data extraction engine for BBC, Reuters, and The Guardian.

tweet_generator.py — Automated content generator converting news insights into tweet-ready posts.

posting.py — Automated publishing module for posting generated tweets.

bbc_improved_data.json — Cleaned and structured article dataset scraped from BBC.

bbc_reuters_guardian_analysis.json — Multi-source comparative analysis dataset across BBC, Reuters, and The Guardian.

robust_news_analysis_fixed.json — Processed and validated news analysis output ready for UI display and tweet generation.

generated_tweets.json — Output store containing generated social media posts queued for publishing.

patent.pdf — Project documentation / patent specification outlining the system architecture and methodology.

🔒 Safety & Best Practices

API & Social Credentials: Store any X/Twitter API keys or scraping tokens used in posting.py and tweet_generator.py securely via environment variables rather than hardcoding them in public commits.

Respectful Crawling: Maintain reasonable request delays in crawler_code.py to avoid rate-limiting from news publishers.

Data Backups: JSON output files (robust_news_analysis_fixed.json, generated_tweets.json) are updated on each run—back up important snapshots before re-running the crawler.

📬 Author & Repository

Author: Rishitha Rumandla (@RishithaRumandla24)

Repository: https://github.com/RishithaRumandla24/News-Aggregator
