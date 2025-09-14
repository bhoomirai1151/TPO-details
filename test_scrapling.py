import os
import asyncio
import requests
import json
import google.generativeai as genai
from dotenv import load_dotenv
from scrapingbee import ScrapingBeeClient

# Config
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
SEARCH_ENGINE_ID = os.getenv("SEARCH_ENGINE_ID", "027c11485ff4248b2")
SCRAPINGBEE_API_KEY = os.getenv("SCRAPINGBEE_API_KEY")

genai.configure(api_key=GEMINI_API_KEY)
genai.configure(api_key=GEMINI_API_KEY)

# NEW FUNCTION: Get college names dynamically using Gemini grounding search
def get_indore_colleges() -> list:
    """Get engineering colleges in Indore using Gemini grounding search."""
    try:
        model = genai.GenerativeModel('gemini-2.5-flash')
        prompt = "Search the web and return a list of top 10 engineering colleges in Indore, Madhya Pradesh, India. Return only the college names, one per line, without numbering or extra text."
        
        response = model.generate_content(prompt)
        response_text = response.text

        # Parse college names from response
        college_names = [name.strip() for name in response_text.strip().split('\n') if name.strip()]
        return college_names[:10]  # Limit to top 10

    except Exception as e:
        print(f"Error getting college names: {e}")
        # Fallback to hardcoded list
        return [
            "MediCaps University Indore",
            "IET DAVV Indore",
            "SGSITS Indore",
            "Acropolis Institute of Technology Indore",
            "Chameli Devi Group of Institutions Indore",
            "Malwa Institute of Technology Indore",
            "Oriental Institute of Science and Technology Indore",
            "Prestige Institute of Engineering Indore",
            "Sage University Indore",
            "Sanghvi Institute of Management and Science Indore"
        ]

def generate_single_search_query(college_name: str) -> str:
    """Generate a single optimized search query for TPO/placement page."""
    try:
        model = genai.GenerativeModel('gemini-2.5-flash')
        prompt = f"Generate the best single search query to find TPO/placement officer contact details for {college_name}. Return only the query text, no explanation."
        response = model.generate_content(prompt)
        return response.text.strip()
    except:
        # Fallback query
        return f"{college_name} TPO placement officer contact details"

def search_urls(query: str) -> list:
    """Search for URLs using Google Custom Search API."""
    try:
        url = "https://www.googleapis.com/customsearch/v1"
        params = {
            'q': query,
            'cx': SEARCH_ENGINE_ID,
            'key': GOOGLE_API_KEY,
            'num': 5  # Get more results since we're using single query
        }
        response = requests.get(url, params=params)
        data = response.json()

        return [{
            'title': item.get('title', ''),
            'link': item.get('link', ''),
            'snippet': item.get('snippet', '')
        } for item in data.get('items', [])]
    except Exception as e:
        print(f"Search error: {e}")
        return []

def select_best_url(college_name: str, results: list) -> str:
    """Select the best URL from search results for TPO information."""
    if not results:
        return None
    try:
        model = genai.GenerativeModel('gemini-2.5-flash')
        results_text = "\n".join([f"{i+1}. {r['title']}\n{r['link']}\nSnippet: {r['snippet']}" for i, r in enumerate(results)])
        prompt = f"""Select the best URL for finding TPO/placement officer contact details for {college_name}.
        
Search results:
{results_text}

Return only the URL that is most likely to contain TPO contact information."""
        
        response = model.generate_content(prompt)
        url = response.text.strip()
        return url if url.startswith('http') else None
    except:
        # Fallback selection logic
        for result in results:
            link_lower = result['link'].lower()
            snippet_lower = result.get('snippet', '').lower()
            
            # Prioritize official college domains and placement-related pages
            if ('ac.in' in link_lower or 'edu' in link_lower) and ('placement' in snippet_lower or 'tpo' in snippet_lower):
                return result['link']
        
        # Second priority: any official domain
        for result in results:
            if 'ac.in' in result['link'] or 'edu' in result['link']:
                return result['link']
        
        # Last resort: first result
        return results[0]['link'] if results else None

def find_tpo_url(college_name: str) -> str:
    """Find the best TPO URL for a college using a single optimized search query."""
    print(f"Finding TPO URL: {college_name}")
    
    # Generate single optimized query
    query = generate_single_search_query(college_name)
    print(f"Search query: {query}")
    
    # Search with single query
    results = search_urls(query)
    
    if not results:
        print("No search results found")
        return None
    
    # Select best URL
    url = select_best_url(college_name, results)
    print(f"Selected URL: {url}" if url else "No suitable URL found")
    return url

async def scrape_tpo_data(college_name: str, url: str):
    """Scrape TPO data from the selected URL using ScrapingBeeAI."""
    if not url:
        return None

    try:
        # Initialize ScrapingBee client
        client = ScrapingBeeClient(api_key=SCRAPINGBEE_API_KEY)
        
        # Scrape the webpage
        response = client.get(
            url,
            params={
                'render_js': 'true',
                'wait': 3000,  # Wait 3 seconds for JS to load
                'block_ads': 'true',
                'block_resources': 'true',
                'premium_proxy': 'true'
            }
        )
        
        if response.status_code == 200:
            # Get the scraped content
            scraped_content = response.content.decode('utf-8')
            
            # Use Gemini to extract TPO data from scraped content
            model = genai.GenerativeModel('gemini-2.5-pro')
            prompt = f"""Extract TPO contact details from this webpage content for {college_name}.

Find: Names, designations, phone numbers, emails of placement officers.

Webpage content:
{scraped_content}  # Limit content to avoid token limits

Return ONLY a valid JSON array in this exact format:
[{{"name": "Name", "designation": "TPO", "mobile": "+91-1234567890", "email": "email@domain.com"}}]

If no TPO contact details are found, return an empty array: []"""
            
            response = model.generate_content(prompt)
            result_text = response.text.strip()
            
            # Try to parse JSON
            try:
                # Clean up the response to extract JSON
                if result_text.startswith('```json'):
                    result_text = result_text.split('```json')[1].split('```')[0]
                elif result_text.startswith('```'):
                    result_text = result_text.split('```')[1].split('```')[0]
                
                tpo_data = json.loads(result_text)
                return tpo_data
            except json.JSONDecodeError:
                print(f"Failed to parse JSON response: {result_text}")
                return None
        else:
            print(f"Failed to scrape URL: {response.status_code}")
            return None

    except Exception as e:
        print(f"Scraping error: {e}")
        return None

async def main():
    """Main function to orchestrate the TPO scraping process."""
    if not all([GOOGLE_API_KEY, GEMINI_API_KEY, SEARCH_ENGINE_ID, SCRAPINGBEE_API_KEY]):
        print("Missing environment variables")
        return

    print("TPO Scraper for Indore Engineering Colleges")
    print("="*50)

    # Get college names dynamically
    print("Getting college names...")
    INDORE_COLLEGES = get_indore_colleges()
    print(f"Found {len(INDORE_COLLEGES)} colleges:")
    for i, college in enumerate(INDORE_COLLEGES, 1):
        print(f"  {i}. {college}")
    print("="*50)

    results = []

    for i, college in enumerate(INDORE_COLLEGES, 1):
        print(f"\n[{i}/{len(INDORE_COLLEGES)}] {college}")

        try:
            # Find TPO URL using single optimized query
            tpo_url = find_tpo_url(college)

            if not tpo_url:
                results.append({"college": college, "status": "no_url", "data": None})
                continue

            # Add delay between requests to be respectful
            if i > 1:
                await asyncio.sleep(5)

            # Scrape TPO data
            tpo_data = await scrape_tpo_data(college, tpo_url)

            results.append({
                "college": college,
                "url": tpo_url,
                "status": "success" if tpo_data else "no_data",
                "data": tpo_data
            })

            if tpo_data:
                print(f"Success: {tpo_data}")

        except Exception as e:
            print(f"Error: {e}")
            results.append({"college": college, "status": "error", "data": None})

    # Print final results
    print(f"\n{'='*50}")
    print("RESULTS")
    print(f"{'='*50}")

    success_count = sum(1 for r in results if r['status'] == 'success')

    for result in results:
        print(f"\n{result['college']}: {result['status']}")
        if result.get('data'):
            print(f"Data: {result['data']}")

    print(f"\nSuccess: {success_count}/{len(INDORE_COLLEGES)}")

    # Save results to JSON file
    with open('tpo_results.json', 'w') as f:
        json.dump(results, f, indent=2)
    print("Saved to: tpo_results.json")

if __name__ == "__main__":
    asyncio.run(main())