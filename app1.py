import requests
from bs4 import BeautifulSoup
import time
import json
import re
from urllib.parse import urljoin, urlparse
from datetime import datetime
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import ollama
import warnings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
warnings.filterwarnings("ignore")


class RobustMultiSiteNewsCrawler:
    def __init__(self, model_name="llama3.2:latest"):
        self.session = requests.Session()
        self.lock = threading.Lock()
        self.model_name = model_name
        
        # Configure robust session with retries and longer timeouts
        retry_strategy = Retry(
            total=3,
            backoff_factor=2,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        
        # Initialize Ollama client
        self.ollama_client = ollama.Client()
        
        # Test Ollama connection
        try:
            response = self.ollama_client.chat(model=self.model_name, messages=[
                {'role': 'user', 'content': 'Hello, test connection'}
            ])
            print(f"✅ Ollama connection successful with model: {self.model_name}")
        except Exception as e:
            print(f"❌ Ollama connection failed: {e}")
            print(f"Make sure Ollama is running: ollama run {self.model_name}")
        
        # Enhanced headers with more realistic browser simulation
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Cache-Control': 'max-age=0',
            'DNT': '1',
            'Sec-Fetch-User': '?1'
        })
        
        # Multi-site configurations
        self.news_sites = {
            'guardian': {
                'base_url': 'https://www.theguardian.com',
                'categories': [
                    'https://www.theguardian.com/international',
                    'https://www.theguardian.com/world',
                    'https://www.theguardian.com/business',
                    'https://www.theguardian.com/technology',
                    'https://www.theguardian.com/sport',
                    'https://www.theguardian.com/environment'
                ],
                'article_selectors': [
                    'a[href*="/2024/"]',
                    'a[href*="/2025/"]',
                    '.fc-item__link',
                    '.u-faux-block-link__overlay',
                    'a[data-link-name="article"]',
                    'h3 a[href]',
                    '[data-component="GuardianCard"] a'
                ],
                'title_selectors': [
                    'h1[data-gu-name="headline"]',
                    'h1',
                    '.content__headline',
                    '[data-gu-name="headline"]'
                ],
                'content_selectors': [
                    '.content__article-body p',
                    'div[data-gu-name="body"] p',
                    '.article-body p',
                    '[data-component="text-block"] p'
                ]
            },
            'reuters': {
                'base_url': 'https://www.reuters.com',
                'categories': [
                    'https://www.reuters.com/world/',
                    'https://www.reuters.com/business/',
                    'https://www.reuters.com/technology/',
                    'https://www.reuters.com/markets/',
                    'https://www.reuters.com/sports/'
                ],
                'article_selectors': [
                    'a[href*="/news/"]',
                    'a[data-testid="Link"]',
                    '.story-title a',
                    'h3 a[href]',
                    '[data-module="ArticleLink"] a',
                    '.media-story-card__headline a',
                    'a[data-testid="Body"]'
                ],
                'title_selectors': [
                    'h1[data-testid="Heading"]',
                    'h1',
                    '.ArticleHeader_headline',
                    'h1[data-module="ArticleHeader"]',
                    '[data-testid="Heading"]'
                ],
                'content_selectors': [
                    '[data-testid="paragraph-0"]',
                    '[data-testid="paragraph-1"]',
                    '[data-testid="paragraph-2"]',
                    'div[data-testid="richTextBody"] p',
                    '.StandardArticleBody_body p',
                    '.ArticleBodyWrapper p',
                    '[data-testid="Body"] p'
                ]
            },
            'bbc': {
                'base_url': 'https://www.bbc.com',
                'categories': [
                    'https://www.bbc.com/news',
                    'https://www.bbc.com/news/world',
                    'https://www.bbc.com/news/business',
                    'https://www.bbc.com/news/technology',
                    'https://www.bbc.com/sport'
                ],
                'article_selectors': [
                    'a[href*="/news/articles/"]',
                    'a[href*="/sport/"]',
                    'a[data-testid="internal-link"]',
                    '.gs-c-promo-heading a',
                    '.media__link',
                    '[data-entityid] a',
                    'h3 a[href*="/articles/"]'
                ],
                'title_selectors': [
                    'h1[data-testid="headline"]',
                    'h1.story-body__h1',
                    'h1',
                    '[data-component="headline"]',
                    '.ssrcss-15xko80-StyledHeading'
                ],
                'content_selectors': [
                    '[data-component="text-block"]',
                    '.story-body__inner p',
                    'div[data-component="text-block"] p',
                    '.ssrcss-uf6wea-RichTextComponentWrapper p',
                    '[data-component="text-block"] div p'
                ]
            }
        }
    
    def safe_str(self, value, default=""):
        """Safely convert value to string"""
        if value is None:
            return default
        return str(value)
    
    def safe_slice(self, text, max_length=90, default="No content"):
        """Safely slice text with None handling"""
        if text is None:
            return default
        text_str = str(text)
        return text_str[:max_length] if len(text_str) > max_length else text_str
    
    def robust_request(self, url, timeout=30, max_retries=2):
        """Make a robust HTTP request with multiple timeout strategies"""
        for attempt in range(max_retries + 1):
            try:
                print(f"🔗 Attempting request to {url} (attempt {attempt + 1})")
                response = self.session.get(url, timeout=timeout)
                response.raise_for_status()
                return response
            except requests.Timeout:
                if attempt < max_retries:
                    wait_time = (attempt + 1) * 5
                    print(f"⏰ Timeout for {url}, retrying in {wait_time}s...")
                    time.sleep(wait_time)
                    timeout = min(timeout * 1.5, 60)  # Increase timeout but cap at 60s
                else:
                    print(f"❌ Final timeout for {url}")
                    return None
            except Exception as e:
                if attempt < max_retries:
                    wait_time = (attempt + 1) * 3
                    print(f"❌ Request failed for {url}: {e}, retrying in {wait_time}s...")
                    time.sleep(wait_time)
                else:
                    print(f"❌ Final failure for {url}: {e}")
                    return None
        return None
    
    def discover_article_urls(self, site_name, site_config, max_per_category=3):
        """Discover article URLs with robust error handling"""
        def fetch_single_category(url):
            try:
                print(f"🔍 [{site_name.upper()}] Discovering from: {url}")
                response = self.robust_request(url, timeout=25)
                
                if not response:
                    return []
                
                soup = BeautifulSoup(response.content, 'html.parser')
                found_links = set()
                
                for selector in site_config['article_selectors']:
                    try:
                        links = soup.select(selector)
                        for link in links:
                            href = link.get('href')
                            if href:
                                full_url = urljoin(url, href)
                                if self.is_valid_article_url(full_url, site_name):
                                    found_links.add(full_url)
                    except Exception as e:
                        print(f"⚠️ [{site_name.upper()}] Selector error: {e}")
                        continue
                
                category_articles = list(found_links)[:max_per_category]
                print(f"✅ [{site_name.upper()}] Found {len(category_articles)} articles from {url}")
                return category_articles
                
            except Exception as e:
                print(f"❌ [{site_name.upper()}] Error discovering from {url}: {e}")
                return []
        
        all_articles = []
        
        # Process categories sequentially to be more respectful
        for url in site_config['categories']:
            try:
                articles = fetch_single_category(url)
                all_articles.extend(articles)
                # Add delay between category requests
                time.sleep(random.uniform(2, 4))
            except Exception as e:
                print(f"❌ [{site_name.upper()}] Category processing error: {e}")
                continue
        
        return list(set(all_articles))
    
    def is_valid_article_url(self, url, site_name):
        """Enhanced URL validation with better filtering"""
        if not url:
            return False
        
        site_config = self.news_sites.get(site_name, {})
        base_url = site_config.get('base_url', '')
        
        if not url.startswith(base_url):
            return False
        
        # Enhanced exclusions
        exclude_patterns = [
            '/live/', '/videos/', '/podcasts/', '/weather/', 
            '/search/', '/contact/', '/about/', '/privacy/',
            '.json', '.xml', '.css', '.js', '.png', '.jpg',
            '#', 'mailto:', 'tel:', '/tag/', '/author/',
            '/newsletters/', '/crosswords/', '/games/',
            '/in_pictures', '/gallery/', '/video/',
            '/topics/', '/programmes/', '/sounds/',
            '/live-', '/index.', '/rss'
        ]
        
        for pattern in exclude_patterns:
            if pattern in url.lower():
                return False
        
        # Site-specific validations with minimum length requirements
        try:
            if site_name == 'bbc':
                return (('/news/' in url or '/sport/' in url) and 
                        ('articles/' in url) and
                        len(url.split('/')[-1]) > 10)
            elif site_name == 'reuters':
                return (any(path in url for path in ['/news/', '/business/', '/world/', '/technology/', '/sports/']) and
                        len(url.split('/')[-1]) > 10)
            elif site_name == 'guardian':
                return (any(year in url for year in ['/2024/', '/2025/']) and 
                        not any(exclude in url for exclude in ['/live-', '/gallery/', '/video/']) and
                        len(url.split('/')[-1]) > 10)
        except Exception as e:
            print(f"⚠️ URL validation error for {url}: {e}")
            return False
        
        return True
    
    def extract_content_direct(self, urls, site_name):
        """Enhanced content extraction with better error handling"""
        print(f"🚀 [{site_name.upper()}] Processing {len(urls)} URLs...")
        
        def extract_single_article(url):
            try:
                print(f"🔄 [{site_name.upper()}] Processing: {url}")
                response = self.robust_request(url, timeout=30)
                
                if not response:
                    return None
                
                soup = BeautifulSoup(response.content, 'html.parser')
                site_config = self.news_sites[site_name]
                
                # Extract title with error handling
                title = ""
                for selector in site_config['title_selectors']:
                    try:
                        title_elem = soup.select_one(selector)
                        if title_elem:
                            title = title_elem.get_text(strip=True)
                            if title:  # Ensure title is not empty
                                break
                    except Exception as e:
                        print(f"⚠️ [{site_name.upper()}] Title selector error: {e}")
                        continue
                
                # Extract content with better filtering
                content_parts = []
                for selector in site_config['content_selectors']:
                    try:
                        elements = soup.select(selector)
                        for elem in elements:
                            text = elem.get_text(strip=True)
                            # More lenient content length check
                            if len(text) > 20 and text not in content_parts:
                                # Filter out navigation and metadata
                                if not any(skip in text.lower() for skip in 
                                         ['share', 'follow', 'subscribe', 'cookie', 'privacy', 'sign up']):
                                    content_parts.append(text)
                            if len(content_parts) >= 10:  # Get more paragraphs
                                break
                        if content_parts:
                            break
                    except Exception as e:
                        print(f"⚠️ [{site_name.upper()}] Content selector error: {e}")
                        continue
                
                content = ' '.join(content_parts)
                
                # More lenient content length requirement
                if len(content) < 50:
                    print(f"⚠️ [{site_name.upper()}] Content too short: {len(content)} chars")
                    return None
                
                article = {
                    'url': url,
                    'title': title or "No title found",
                    'content': content[:5000],  # Increased content length
                    'source': site_name,
                    'extracted_at': datetime.now().isoformat(),
                    'word_count': len(content.split()),
                    'category': self.categorize_url(url)
                }
                
                print(f"✅ [{site_name.upper()}] Extracted: {title[:50]}... ({len(content)} chars)")
                return article
                
            except Exception as e:
                print(f"❌ [{site_name.upper()}] Error extracting {url}: {e}")
                return None
        
        # Sequential processing to avoid overwhelming servers
        articles = []
        for i, url in enumerate(urls, 1):
            try:
                article = extract_single_article(url)
                if article:
                    articles.append(article)
                # Add delay between article extractions
                time.sleep(random.uniform(2, 4))
            except Exception as e:
                print(f"❌ [{site_name.upper()}] Processing error for URL {i}: {e}")
                continue
        
        print(f"✅ [{site_name.upper()}] Successfully extracted {len(articles)} articles")
        return articles
    
    def categorize_url(self, url):
        """Enhanced URL categorization"""
        if not url:
            return 'general'
        
        url_lower = url.lower()
        
        try:
            if any(keyword in url_lower for keyword in ['/world/', '/international/', '/global/']):
                return 'world'
            elif any(keyword in url_lower for keyword in ['/business/', '/economy/', '/finance/', '/markets/']):
                return 'business'
            elif any(keyword in url_lower for keyword in ['/technology/', '/tech/', '/science/']):
                return 'technology'
            elif any(keyword in url_lower for keyword in ['/politics/', '/government/']):
                return 'politics'
            elif any(keyword in url_lower for keyword in ['/health/', '/medical/']):
                return 'health'
            elif any(keyword in url_lower for keyword in ['/sport/', '/sports/', '/football/']):
                return 'sports'
            elif any(keyword in url_lower for keyword in ['/entertainment/', '/culture/', '/arts/']):
                return 'entertainment'
            elif any(keyword in url_lower for keyword in ['/environment/', '/climate/']):
                return 'environment'
            else:
                return 'general'
        except Exception as e:
            print(f"⚠️ Categorization error for {url}: {e}")
            return 'general'
    
    def analyze_with_ollama_fast(self, content, category, source):
        """Analyze article content with Ollama and robust error handling"""
        try:
            # Limit content size for faster processing
            limited_content = content[:1000] if content else "No content available"
            
            prompt = f"""Analyze this {category} news article from {source}. Return only JSON:

Content: {limited_content}...

{{"headline":"Main headline","summary":"Brief summary","key_topics":["topic1","topic2"],"sentiment":"positive/negative/neutral","urgency":"high/medium/low","entities":["person1","org1","location1"]}}"""
            
            response = self.ollama_client.chat(
                model=self.model_name,
                messages=[{'role': 'user', 'content': prompt}],
                options={
                    'temperature': 0.1, 
                    'num_predict': 200,
                    'top_k': 10,
                    'top_p': 0.9
                }
            )
            
            response_text = response['message']['content'].strip()
            
            # JSON extraction with multiple attempts
            if response_text.startswith('{'):
                try:
                    return json.loads(response_text)
                except json.JSONDecodeError:
                    pass
            
            # Try to find JSON in the response
            json_match = re.search(r'\{[^{}]*\}', response_text, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group())
                except json.JSONDecodeError:
                    pass
            
            # If JSON parsing fails, create from response text
            print(f"⚠️ [{source.upper()}] JSON parsing failed, using fallback")
            
        except Exception as e:
            print(f"⚠️ Analysis failed for {source}: {e}")
        
        # Robust fallback with guaranteed string values
        return {
            "headline": "Analysis unavailable",
            "summary": "Could not generate summary",
            "key_topics": [],
            "sentiment": "neutral",
            "urgency": "medium",
            "entities": []
        }
    
    def process_articles_parallel(self, articles):
        """Process articles with AI analysis and comprehensive error handling"""
        print(f"🤖 Analyzing {len(articles)} articles with AI...")
        
        def analyze_single_article(article):
            try:
                analysis = self.analyze_with_ollama_fast(
                    article.get('content', ''), 
                    article.get('category', 'general'), 
                    article.get('source', 'unknown')
                )
                
                # Ensure all required fields exist with safe defaults
                article['ai_analysis'] = analysis
                article['summary'] = self.safe_str(analysis.get('summary'), 'No summary available')
                article['topics'] = analysis.get('key_topics', []) if isinstance(analysis.get('key_topics'), list) else []
                article['sentiment'] = self.safe_str(analysis.get('sentiment'), 'neutral')
                article['urgency'] = self.safe_str(analysis.get('urgency'), 'medium')
                article['entities'] = analysis.get('entities', []) if isinstance(analysis.get('entities'), list) else []
                
                print(f"✅ Analyzed: {self.safe_slice(article.get('title', 'Untitled'), 50)}...")
                return article
                
            except Exception as e:
                print(f"❌ Analysis error: {e}")
                # Ensure fallback values are properly set
                article['summary'] = 'Analysis failed - no summary available'
                article['sentiment'] = 'neutral'
                article['urgency'] = 'medium'
                article['topics'] = []
                article['entities'] = []
                article['ai_analysis'] = {}
                return article
        
        # Sequential processing for AI analysis to avoid overloading
        processed_articles = []
        for i, article in enumerate(articles, 1):
            try:
                processed_article = analyze_single_article(article)
                processed_articles.append(processed_article)
                time.sleep(1)  # Brief pause between AI calls
                print(f"📊 Progress: {i}/{len(articles)} articles analyzed")
            except Exception as e:
                print(f"❌ Article {i} processing error: {e}")
                # Still add the article with minimal processing
                article['summary'] = 'Processing failed'
                article['sentiment'] = 'neutral'
                article['urgency'] = 'medium'
                article['topics'] = []
                article['entities'] = []
                processed_articles.append(article)
        
        return processed_articles
    
    def generate_cross_site_analysis(self, all_articles):
        """Generate comprehensive cross-site analysis with error handling"""
        if not all_articles:
            return {}
        
        try:
            # Collect data across sites
            source_distribution = {}
            category_distribution = {}
            all_topics = []
            all_entities = []
            sentiments = []
            urgency_levels = []
            
            for article in all_articles:
                try:
                    source = self.safe_str(article.get('source'), 'unknown')
                    source_distribution[source] = source_distribution.get(source, 0) + 1
                    
                    category = self.safe_str(article.get('category'), 'general')
                    category_distribution[category] = category_distribution.get(category, 0) + 1
                    
                    topics = article.get('topics', [])
                    if isinstance(topics, list):
                        all_topics.extend(topics)
                    
                    entities = article.get('entities', [])
                    if isinstance(entities, list):
                        all_entities.extend(entities)
                    
                    sentiments.append(self.safe_str(article.get('sentiment'), 'neutral'))
                    urgency_levels.append(self.safe_str(article.get('urgency'), 'medium'))
                except Exception as e:
                    print(f"⚠️ Error processing article in analysis: {e}")
                    continue
            
            # Count occurrences with error handling
            topic_counts = {}
            for topic in all_topics:
                if topic and isinstance(topic, str):
                    topic_counts[topic] = topic_counts.get(topic, 0) + 1
            
            entity_counts = {}
            for entity in all_entities:
                if entity and isinstance(entity, str):
                    entity_counts[entity] = entity_counts.get(entity, 0) + 1
            
            sentiment_dist = {'positive': 0, 'negative': 0, 'neutral': 0}
            for s in sentiments:
                if s in sentiment_dist:
                    sentiment_dist[s] += 1
            
            urgency_dist = {'high': 0, 'medium': 0, 'low': 0}
            for u in urgency_levels:
                if u in urgency_dist:
                    urgency_dist[u] += 1
            
            return {
                'total_articles': len(all_articles),
                'sources_covered': len(source_distribution),
                'source_distribution': source_distribution,
                'category_distribution': category_distribution,
                'top_topics': sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)[:15],
                'top_entities': sorted(entity_counts.items(), key=lambda x: x[1], reverse=True)[:15],
                'sentiment_analysis': sentiment_dist,
                'urgency_analysis': urgency_dist,
                'avg_word_count': sum(a.get('word_count', 0) for a in all_articles) / len(all_articles) if all_articles else 0
            }
        except Exception as e:
            print(f"❌ Error in cross-site analysis: {e}")
            return {'error': 'Analysis failed', 'total_articles': len(all_articles)}
    
    def crawl_all_news_sites(self, max_articles_per_site=6):
        """Main crawling function with enhanced reliability"""
        print("🚀 Starting Robust Multi-Site News Crawler (BBC + Reuters + Guardian)")
        
        all_data = {
            'crawl_metadata': {
                'started': datetime.now().isoformat(),
                'target_sites': list(self.news_sites.keys()),
                'method': 'Robust Multi-Site Scraping + AI Analysis',
                'model_used': self.model_name,
                'version': '5.0-ROBUST-FIXED'
            },
            'sites': {},
            'cross_site_analysis': {},
            'all_articles': []
        }
        
        all_articles = []
        
        # Process each news site with comprehensive error handling
        for site_name, site_config in self.news_sites.items():
            print(f"\n🌐 Processing {site_name.upper()}...")
            
            try:
                # Discover articles with reduced load per category
                article_urls = self.discover_article_urls(site_name, site_config, max_per_category=3)
                
                if not article_urls:
                    print(f"⚠️ No articles found for {site_name}")
                    continue
                
                print(f"📊 Found {len(article_urls)} URLs for {site_name}")
                
                # Extract content from fewer URLs to ensure quality
                site_articles = self.extract_content_direct(article_urls[:max_articles_per_site], site_name)
                
                if site_articles:
                    # AI analysis
                    processed_articles = self.process_articles_parallel(site_articles)
                    
                    # Store site data
                    site_data = {
                        'site_name': site_name,
                        'base_url': site_config['base_url'],
                        'total_articles': len(processed_articles),
                        'articles': processed_articles,
                        'site_summary': self.generate_cross_site_analysis(processed_articles)
                    }
                    
                    all_data['sites'][site_name] = site_data
                    all_articles.extend(processed_articles)
                    
                    print(f"✅ {site_name.upper()}: {len(processed_articles)} articles processed")
                else:
                    print(f"⚠️ No valid articles extracted from {site_name}")
                    
                # Extended delay between sites
                time.sleep(random.uniform(3, 6))
                    
            except Exception as e:
                print(f"❌ Error processing {site_name}: {e}")
                continue
        
        # Generate cross-site analysis
        all_data['all_articles'] = all_articles
        all_data['cross_site_analysis'] = self.generate_cross_site_analysis(all_articles)
        all_data['crawl_metadata']['completed'] = datetime.now().isoformat()
        all_data['crawl_metadata']['success'] = len(all_articles) > 0
        all_data['crawl_metadata']['total_articles'] = len(all_articles)
        
        return all_data
    
    def save_data(self, data, filename='robust_news_analysis.json'):
        """Save data to JSON file with error handling"""
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"\n💾 Data saved to {filename}")
            return True
        except Exception as e:
            print(f"❌ Error saving data: {e}")
            return False
    
    def print_comprehensive_results(self, data):
        """Print comprehensive results summary with complete error handling"""
        print("\n" + "="*100)
        print("🌍 ROBUST MULTI-SITE NEWS CRAWLER RESULTS")
        print("="*100)
        
        if not data or not data.get('all_articles'):
            print("❌ No data available")
            return
        
        try:
            cross_analysis = data.get('cross_site_analysis', {})
            crawl_meta = data.get('crawl_metadata', {})
            
            # Print overview
            print(f"📊 **OVERVIEW**")
            print(f"   Total Articles: {cross_analysis.get('total_articles', 0)}")
            print(f"   News Sources: {cross_analysis.get('sources_covered', 0)}")
            print(f"   Average Words: {cross_analysis.get('avg_word_count', 0):.0f}")
            print(f"   Crawl Duration: {self.safe_str(crawl_meta.get('started', ''))[:19]} to {self.safe_str(crawl_meta.get('completed', ''))[:19]}")
            
            # Print source breakdown
            print(f"\n📰 **SOURCE BREAKDOWN**")
            source_dist = cross_analysis.get('source_distribution', {})
            for source, count in source_dist.items():
                print(f"   {self.safe_str(source).upper()}: {count} articles")
            
            # Print category breakdown
            print(f"\n📂 **CATEGORY BREAKDOWN**")
            cat_dist = cross_analysis.get('category_distribution', {})
            for category, count in cat_dist.items():
                print(f"   {self.safe_str(category).title()}: {count} articles")
            
            # Print top topics across all sites
            print(f"\n🔥 **TOP CROSS-SITE TOPICS**")
            top_topics = cross_analysis.get('top_topics', [])[:10]
            for i, (topic, count) in enumerate(top_topics, 1):
                print(f"   {i}. {self.safe_str(topic)} ({count} mentions)")
            
            # Print sentiment analysis
            print(f"\n😊 **SENTIMENT ANALYSIS**")
            sentiment = cross_analysis.get('sentiment_analysis', {})
            total_articles = cross_analysis.get('total_articles', 1)
            for sentiment_type, count in sentiment.items():
                percentage = (count / total_articles) * 100 if total_articles > 0 else 0
                print(f"   {self.safe_str(sentiment_type).title()}: {count} articles ({percentage:.1f}%)")
            
            # Print urgency analysis
            print(f"\n⚡ **URGENCY ANALYSIS**")
            urgency = cross_analysis.get('urgency_analysis', {})
            for urgency_type, count in urgency.items():
                percentage = (count / total_articles) * 100 if total_articles > 0 else 0
                print(f"   {self.safe_str(urgency_type).title()}: {count} articles ({percentage:.1f}%)")
            
            # Print top entities
            print(f"\n👥 **TOP ENTITIES MENTIONED**")
            top_entities = cross_analysis.get('top_entities', [])[:10]
            for i, (entity, count) in enumerate(top_entities, 1):
                print(f"   {i}. {self.safe_str(entity)} ({count} mentions)")
            
            # Print ALL articles with URLs - COMPLETELY SAFE
            print(f"\n📄 **ALL EXTRACTED ARTICLES WITH URLs**")
            articles = data.get('all_articles', [])
            
            if not articles:
                print("   No articles were extracted.")
            else:
                for i, article in enumerate(articles, 1):
                    try:
                        # Completely safe string handling
                        title = self.safe_slice(article.get('title'), 75, 'No title')
                        summary = self.safe_slice(article.get('summary'), 90, 'No summary available')
                        source = self.safe_str(article.get('source'), 'Unknown')
                        category = self.safe_str(article.get('category'), 'general')
                        sentiment = self.safe_str(article.get('sentiment'), 'neutral')
                        url = self.safe_str(article.get('url'), 'No URL')
                        word_count = article.get('word_count', 0)
                        
                        print(f"\n   {i}. [{source.upper()}] {title}...")
                        print(f"      Summary: {summary}...")
                        print(f"      Category: {category} | Sentiment: {sentiment} | Words: {word_count}")
                        print(f"      URL: {url}")
                        
                    except Exception as e:
                        print(f"   {i}. Error displaying article: {e}")
            
            print("\n" + "="*100)
            print("🎉 Robust crawling completed successfully!")
            print(f"📊 Total articles successfully processed: {len(articles)}")
            
        except Exception as e:
            print(f"❌ Error in results display: {e}")
            print("Raw data available but display failed.")


# Usage with improved settings
if __name__ == "__main__":
    print("🌍 Robust Multi-Site News Crawler - Error-Free Version!")
    
    try:
        # Initialize robust crawler
        crawler = RobustMultiSiteNewsCrawler(model_name="llama3.2:latest")
        
        # Run with conservative settings
        print("🚀 Starting robust news crawl...")
        data = crawler.crawl_all_news_sites(max_articles_per_site=6)
        
        if data and data.get('cross_site_analysis', {}).get('total_articles', 0) > 0:
            # Print comprehensive results
            crawler.print_comprehensive_results(data)
            
            # Save data
            crawler.save_data(data, 'robust_news_analysis_fixed.json')
            
            print(f"\n✅ Robust crawling completed successfully!")
            print(f"📁 Data saved to: robust_news_analysis_fixed.json")
            print(f"📊 Total articles: {data.get('cross_site_analysis', {}).get('total_articles', 0)}")
        else:
            print("❌ No articles extracted. Check your internet connection and try again.")
            
    except Exception as e:
        print(f"❌ Critical error: {e}")
        print("Please check your setup and try again.")
