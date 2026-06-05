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
warnings.filterwarnings("ignore")


class MultiSiteNewsCrawler:
    def __init__(self, model_name="llama3.2:latest"):
        self.session = requests.Session()
        self.lock = threading.Lock()
        self.model_name = model_name
        
        # Initialize Ollama client
        self.ollama_client = ollama.Client()
        
        # Test Ollama connection
        try:
            response = self.ollama_client.chat(model=self.model_name, messages=[
                {'role': 'user', 'content': 'Hello, are you working?'}
            ])
            print(f"✅ Ollama connection successful with model: {self.model_name}")
        except Exception as e:
            print(f"❌ Ollama connection failed: {e}")
            print(f"Make sure Ollama is running and the model is installed: ollama run {self.model_name}")
        
        # Enhanced headers to appear more like a real browser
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
            'Cache-Control': 'max-age=0'
        })
        
        # Multi-site configurations (BBC + Reuters + Guardian)
        self.news_sites = {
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
                    'a[href*="/news/"]',
                    'a[href*="/sport/"]',
                    'a[data-testid="internal-link"]',
                    '.gs-c-promo-heading a',
                    '.media__link'
                ],
                'title_selectors': [
                    'h1[data-testid="headline"]',
                    'h1.story-body__h1',
                    'h1'
                ],
                'content_selectors': [
                    '[data-component="text-block"]',
                    '.story-body__inner p',
                    'div[data-component="text-block"] p'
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
                    '[data-module="ArticleLink"] a'
                ],
                'title_selectors': [
                    'h1[data-testid="Heading"]',
                    'h1',
                    '.ArticleHeader_headline',
                    'h1[data-module="ArticleHeader"]'
                ],
                'content_selectors': [
                    '[data-testid="paragraph-0"]',
                    '[data-testid="paragraph-1"]',
                    '[data-testid="paragraph-2"]',
                    'div[data-testid="richTextBody"] p',
                    '.StandardArticleBody_body p'
                ]
            },
            'guardian': {
                'base_url': 'https://www.theguardian.com',
                'categories': [
                    'https://www.theguardian.com/international',
                    'https://www.theguardian.com/world',
                    'https://www.theguardian.com/business',
                    'https://www.theguardian.com/technology',
                    'https://www.theguardian.com/sport'
                ],
                'article_selectors': [
                    'a[href*="/2024/"]',
                    'a[href*="/2025/"]',
                    '.fc-item__link',
                    '.u-faux-block-link__overlay',
                    'a[data-link-name="article"]',
                    'h3 a[href]'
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
            }
        }
        
    def discover_article_urls(self, site_name, site_config, max_per_category=5):
        """Discover actual article URLs from category pages"""
        def fetch_single_category(url):
            try:
                print(f"🔍 [{site_name.upper()}] Discovering from: {url}")
                response = self.session.get(url, timeout=15)
                response.raise_for_status()
                
                soup = BeautifulSoup(response.content, 'html.parser')
                found_links = set()
                
                for selector in site_config['article_selectors']:
                    links = soup.select(selector)
                    for link in links:
                        href = link.get('href')
                        if href:
                            full_url = urljoin(url, href)
                            if self.is_valid_article_url(full_url, site_name):
                                found_links.add(full_url)
                
                category_articles = list(found_links)[:max_per_category]
                print(f"✅ [{site_name.upper()}] Found {len(category_articles)} articles")
                return category_articles
                
            except Exception as e:
                print(f"❌ [{site_name.upper()}] Error: {e}")
                return []
        
        all_articles = []
        with ThreadPoolExecutor(max_workers=3) as executor:
            future_to_url = {executor.submit(fetch_single_category, url): url 
                            for url in site_config['categories']}
            
            for future in as_completed(future_to_url):
                try:
                    articles = future.result()
                    all_articles.extend(articles)
                except Exception as e:
                    print(f"❌ [{site_name.upper()}] Discovery error: {e}")
        
        return list(set(all_articles))
    
    def is_valid_article_url(self, url, site_name):
        """Check if URL is a valid article for the specific site"""
        if not url:
            return False
        
        site_config = self.news_sites.get(site_name, {})
        base_url = site_config.get('base_url', '')
        
        if not url.startswith(base_url):
            return False
        
        # Common exclusions
        exclude_patterns = [
            '/live/', '/videos/', '/podcasts/', '/weather/', 
            '/search/', '/contact/', '/about/', '/privacy/',
            '.json', '.xml', '.css', '.js', '.png', '.jpg',
            '#', 'mailto:', 'tel:', '/tag/', '/author/',
            '/newsletters/', '/crosswords/', '/games/'
        ]
        
        for pattern in exclude_patterns:
            if pattern in url.lower():
                return False
        
        # Site-specific validations
        if site_name == 'bbc':
            return '/news/' in url or '/sport/' in url
        elif site_name == 'reuters':
            return any(path in url for path in ['/news/', '/business/', '/world/', '/technology/', '/sports/'])
        elif site_name == 'guardian':
            return any(year in url for year in ['/2024/', '/2025/']) and not any(exclude in url for exclude in ['/live-', '/gallery/', '/video/'])
        
        return True
    
    def extract_content_direct(self, urls, site_name):
        """Extract content from articles using site-specific selectors"""
        print(f"🚀 [{site_name.upper()}] Processing {len(urls)} URLs...")
        
        def extract_single_article(url):
            try:
                print(f"🔄 [{site_name.upper()}] Processing: {url}")
                response = self.session.get(url, timeout=20)
                response.raise_for_status()
                
                soup = BeautifulSoup(response.content, 'html.parser')
                site_config = self.news_sites[site_name]
                
                # Extract title
                title = ""
                for selector in site_config['title_selectors']:
                    title_elem = soup.select_one(selector)
                    if title_elem:
                        title = title_elem.get_text(strip=True)
                        break
                
                # Extract content
                content_parts = []
                for selector in site_config['content_selectors']:
                    elements = soup.select(selector)
                    for elem in elements:
                        text = elem.get_text(strip=True)
                        if len(text) > 30 and text not in content_parts:
                            content_parts.append(text)
                        if len(content_parts) >= 8:  # Get sufficient paragraphs
                            break
                    if content_parts:
                        break
                
                content = ' '.join(content_parts)
                
                if len(content) < 100:
                    print(f"⚠️ [{site_name.upper()}] Content too short")
                    return None
                
                article = {
                    'url': url,
                    'title': title or "No title found",
                    'content': content[:4000],  # Limit content length
                    'source': site_name,
                    'extracted_at': datetime.now().isoformat(),
                    'word_count': len(content.split()),
                    'category': self.categorize_url(url)
                }
                
                print(f"✅ [{site_name.upper()}] Extracted: {title[:50]}...")
                return article
                
            except Exception as e:
                print(f"❌ [{site_name.upper()}] Error extracting {url}: {e}")
                return None
        
        # Process articles with controlled parallelization
        articles = []
        with ThreadPoolExecutor(max_workers=2) as executor:
            future_to_url = {executor.submit(extract_single_article, url): url for url in urls}
            
            for future in as_completed(future_to_url):
                try:
                    article = future.result()
                    if article:
                        articles.append(article)
                except Exception as e:
                    print(f"❌ [{site_name.upper()}] Article extraction error: {e}")
        
        print(f"✅ [{site_name.upper()}] Successfully extracted {len(articles)} articles")
        return articles
    
    def categorize_url(self, url):
        """Categorize URL based on path"""
        url_lower = url.lower()
        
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
    
    def analyze_with_ollama_fast(self, content, category, source):
        """Analyze article content with Ollama"""
        prompt = f"""Analyze this {category} news article from {source}. Return only JSON:

Content: {content[:800]}...

{{"headline":"Main headline","summary":"Brief summary","key_topics":["topic1","topic2"],"sentiment":"positive/negative/neutral","urgency":"high/medium/low","entities":["person1","org1","location1"]}}"""
        
        try:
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
            
            # JSON extraction
            if response_text.startswith('{'):
                try:
                    return json.loads(response_text)
                except:
                    pass
            
            json_match = re.search(r'\{[^}]*\}', response_text, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group())
                except:
                    pass
            
        except Exception as e:
            print(f"⚠️ Analysis failed for {source}: {e}")
            
        # Fallback
        return {
            "headline": "Analysis failed",
            "summary": "Could not analyze content",
            "key_topics": [],
            "sentiment": "neutral",
            "urgency": "medium",
            "entities": []
        }
    
    def process_articles_parallel(self, articles):
        """Process articles with AI analysis"""
        print(f"🤖 Analyzing {len(articles)} articles with AI...")
        
        def analyze_single_article(article):
            try:
                analysis = self.analyze_with_ollama_fast(
                    article['content'], 
                    article['category'], 
                    article['source']
                )
                
                article['ai_analysis'] = analysis
                article['summary'] = analysis.get('summary', '')
                article['topics'] = analysis.get('key_topics', [])
                article['sentiment'] = analysis.get('sentiment', 'neutral')
                article['urgency'] = analysis.get('urgency', 'medium')
                article['entities'] = analysis.get('entities', [])
                
                print(f"✅ Analyzed: {article.get('title', 'Untitled')[:50]}...")
                return article
            except Exception as e:
                print(f"❌ Analysis error: {e}")
                return article
        
        processed_articles = []
        with ThreadPoolExecutor(max_workers=2) as executor:
            future_to_article = {executor.submit(analyze_single_article, article): article 
                               for article in articles}
            
            for future in as_completed(future_to_article):
                try:
                    processed_article = future.result()
                    processed_articles.append(processed_article)
                except Exception as e:
                    print(f"❌ Processing error: {e}")
        
        return processed_articles
    
    def generate_cross_site_analysis(self, all_articles):
        """Generate comprehensive cross-site analysis"""
        if not all_articles:
            return {}
        
        # Collect data across sites
        source_distribution = {}
        category_distribution = {}
        all_topics = []
        all_entities = []
        sentiments = []
        urgency_levels = []
        
        for article in all_articles:
            source = article.get('source', 'unknown')
            source_distribution[source] = source_distribution.get(source, 0) + 1
            
            category = article.get('category', 'general')
            category_distribution[category] = category_distribution.get(category, 0) + 1
            
            all_topics.extend(article.get('topics', []))
            all_entities.extend(article.get('entities', []))
            sentiments.append(article.get('sentiment', 'neutral'))
            urgency_levels.append(article.get('urgency', 'medium'))
        
        # Count occurrences
        topic_counts = {}
        for topic in all_topics:
            topic_counts[topic] = topic_counts.get(topic, 0) + 1
        
        entity_counts = {}
        for entity in all_entities:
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
    
    def crawl_all_news_sites(self, max_articles_per_site=12):
        """Main crawling function for all news sites"""
        print("🚀 Starting Multi-Site News Crawler (BBC + Reuters + Guardian)")
        
        all_data = {
            'crawl_metadata': {
                'started': datetime.now().isoformat(),
                'target_sites': list(self.news_sites.keys()),
                'method': 'Multi-Site Scraping + AI Analysis',
                'model_used': self.model_name,
                'version': '4.0-MULTISITE'
            },
            'sites': {},
            'cross_site_analysis': {},
            'all_articles': []
        }
        
        all_articles = []
        
        # Process each news site
        for site_name, site_config in self.news_sites.items():
            print(f"\n🌐 Processing {site_name.upper()}...")
            
            try:
                # Discover articles
                article_urls = self.discover_article_urls(site_name, site_config, max_per_category=4)
                
                if not article_urls:
                    print(f"⚠️ No articles found for {site_name}")
                    continue
                
                # Extract content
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
                    
                    print(f"✅ {site_name}: {len(processed_articles)} articles processed")
                else:
                    print(f"⚠️ No valid articles extracted from {site_name}")
                    
                # Add delay between sites
                time.sleep(random.uniform(2, 4))
                    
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
    
    def save_data(self, data, filename='bbc_reuters_guardian_news.json'):
        """Save data to JSON file"""
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            print(f"\n💾 Data saved to {filename}")
            return True
        except Exception as e:
            print(f"❌ Error saving data: {e}")
            return False
    
    def print_comprehensive_results(self, data):
        """Print comprehensive results summary"""
        print("\n" + "="*100)
        print("🌍 MULTI-SITE NEWS CRAWLER RESULTS (BBC + Reuters + Guardian)")
        print("="*100)
        
        if not data or not data.get('all_articles'):
            print("❌ No data available")
            return
        
        cross_analysis = data.get('cross_site_analysis', {})
        crawl_meta = data.get('crawl_metadata', {})
        
        # Print overview
        print(f"📊 **OVERVIEW**")
        print(f"   Total Articles: {cross_analysis.get('total_articles', 0)}")
        print(f"   News Sources: {cross_analysis.get('sources_covered', 0)}")
        print(f"   Average Words: {cross_analysis.get('avg_word_count', 0):.0f}")
        print(f"   Crawl Duration: {crawl_meta.get('started', '')} to {crawl_meta.get('completed', '')}")
        
        # Print source breakdown
        print(f"\n📰 **SOURCE BREAKDOWN**")
        source_dist = cross_analysis.get('source_distribution', {})
        for source, count in source_dist.items():
            print(f"   {source.upper()}: {count} articles")
        
        # Print category breakdown
        print(f"\n📂 **CATEGORY BREAKDOWN**")
        cat_dist = cross_analysis.get('category_distribution', {})
        for category, count in cat_dist.items():
            print(f"   {category.title()}: {count} articles")
        
        # Print top topics across all sites
        print(f"\n🔥 **TOP CROSS-SITE TOPICS**")
        top_topics = cross_analysis.get('top_topics', [])[:10]
        for i, (topic, count) in enumerate(top_topics, 1):
            print(f"   {i}. {topic} ({count} mentions)")
        
        # Print sentiment analysis
        print(f"\n😊 **SENTIMENT ANALYSIS**")
        sentiment = cross_analysis.get('sentiment_analysis', {})
        for sentiment_type, count in sentiment.items():
            percentage = (count / cross_analysis.get('total_articles', 1)) * 100
            print(f"   {sentiment_type.title()}: {count} articles ({percentage:.1f}%)")
        
        # Print urgency analysis
        print(f"\n⚡ **URGENCY ANALYSIS**")
        urgency = cross_analysis.get('urgency_analysis', {})
        for urgency_type, count in urgency.items():
            percentage = (count / cross_analysis.get('total_articles', 1)) * 100
            print(f"   {urgency_type.title()}: {count} articles ({percentage:.1f}%)")
        
        # Print top entities
        print(f"\n👥 **TOP ENTITIES MENTIONED**")
        top_entities = cross_analysis.get('top_entities', [])[:10]
        for i, (entity, count) in enumerate(top_entities, 1):
            print(f"   {i}. {entity} ({count} mentions)")
        
        # Print sample articles with URLs
        print(f"\n📄 **SAMPLE ARTICLES WITH URLs**")
        articles = data.get('all_articles', [])
        for i, article in enumerate(articles[:9], 1):
            print(f"   {i}. [{article.get('source', 'Unknown').upper()}] {article.get('title', 'No title')[:75]}...")
            print(f"      Summary: {article.get('summary', 'No summary')[:90]}...")
            print(f"      Category: {article.get('category', 'general')} | Sentiment: {article.get('sentiment', 'neutral')}")
            print(f"      URL: {article.get('url', '')}")
            print()
        
        print("="*100)
        print("🎉 Multi-site crawling completed successfully!")


# Usage Example
if __name__ == "__main__":
    print("🌍 Multi-Site News Crawler - BBC + Reuters + Guardian!")
    
    # Initialize crawler
    crawler = MultiSiteNewsCrawler(model_name="llama3.2:latest")
    
    # Run the crawler
    print("🚀 Starting comprehensive news crawl...")
    data = crawler.crawl_all_news_sites(max_articles_per_site=10)
    
    if data and data.get('cross_site_analysis', {}).get('total_articles', 0) > 0:
        # Print comprehensive results
        crawler.print_comprehensive_results(data)
        
        # Save data
        crawler.save_data(data, 'bbc_reuters_guardian_analysis.json')
        
        print(f"\n✅ Multi-site crawling completed successfully!")
        print(f"📁 Data saved to: bbc_reuters_guardian_analysis.json")
        print(f"📊 Total articles analyzed: {data.get('cross_site_analysis', {}).get('total_articles', 0)}")
    else:
        print("❌ No articles were successfully extracted.")
        print("Possible issues:")
        print("- Network connectivity problems")
        print("- Websites blocking requests")
        print("- Ollama service not running")
        print("- Rate limiting from news sites")
