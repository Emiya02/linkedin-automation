"""
Profile parsing from LinkedIn search results.
"""

import re
from typing import List, Optional
from datetime import datetime

from loguru import logger

from ..browser.browser import BrowserEngine
from ..utils.models import Profile


# Selectors for search results
SEARCH_RESULT_ITEM = "li.reusable-search__result-container"
PROFILE_LINK = "a.app-aware-link"
PROFILE_NAME = "span.entity-result__title-text a span[aria-hidden='true']"
PROFILE_HEADLINE = "div.entity-result__primary-subtitle"
PROFILE_LOCATION = "div.entity-result__secondary-subtitle"


class ProfileParser:
    """
    Parses profile information from LinkedIn pages.
    """
    
    def __init__(self, browser: BrowserEngine):
        self.browser = browser
    
    async def parse_search_results(self) -> List[Profile]:
        """
        Parse profiles from the current search results page.
        
        Returns:
            List of Profile objects.
        """
        profiles = []
        
        try:
            # Get all search result items
            items = await self.browser.get_all_elements(SEARCH_RESULT_ITEM)
            logger.debug(f"Found {len(items)} search result items")
            
            for i, item in enumerate(items):
                try:
                    profile = await self._parse_result_item(item)
                    if profile:
                        profiles.append(profile)
                except Exception as e:
                    logger.debug(f"Failed to parse result item {i}: {e}")
                    continue
            
        except Exception as e:
            logger.error(f"Failed to parse search results: {e}")
        
        return profiles
    
    async def _parse_result_item(self, item) -> Optional[Profile]:
        """Parse a single search result item."""
        try:
            # Get profile URL
            link_element = await item.query_selector(PROFILE_LINK)
            if not link_element:
                return None
            
            url = await link_element.get_attribute("href")
            if not url or "/in/" not in url:
                return None
            
            # Clean URL (remove query parameters)
            url = self._clean_profile_url(url)
            
            # Get name
            name_element = await item.query_selector(PROFILE_NAME)
            name = ""
            if name_element:
                name = await name_element.text_content() or ""
                name = name.strip()
            
            # Get headline
            headline_element = await item.query_selector(PROFILE_HEADLINE)
            headline = ""
            if headline_element:
                headline = await headline_element.text_content() or ""
                headline = headline.strip()
            
            # Get location
            location_element = await item.query_selector(PROFILE_LOCATION)
            location = ""
            if location_element:
                location = await location_element.text_content() or ""
                location = location.strip()
            
            # Extract first name and company from headline
            first_name, last_name = self._split_name(name)
            company = self._extract_company(headline)
            title = self._extract_title(headline)
            
            return Profile(
                url=url,
                name=name,
                first_name=first_name,
                last_name=last_name,
                headline=headline,
                company=company,
                location=location,
                title=title,
                scraped_at=datetime.now(),
            )
            
        except Exception as e:
            logger.debug(f"Error parsing result item: {e}")
            return None
    
    async def parse_profile_page(self) -> Optional[Profile]:
        """
        Parse profile information from a profile page.
        
        Returns:
            Profile object if successful, None otherwise.
        """
        try:
            url = await self.browser.get_current_url()
            
            # Get name from the profile page
            name = await self.browser.get_text("h1.text-heading-xlarge")
            
            # Get headline
            headline = await self.browser.get_text("div.text-body-medium")
            
            # Get location
            location = await self.browser.get_text("span.text-body-small:has-text('•')")
            
            first_name, last_name = self._split_name(name)
            company = self._extract_company(headline)
            title = self._extract_title(headline)
            
            return Profile(
                url=self._clean_profile_url(url),
                name=name.strip(),
                first_name=first_name,
                last_name=last_name,
                headline=headline.strip(),
                company=company,
                location=location.strip(),
                title=title,
                scraped_at=datetime.now(),
            )
            
        except Exception as e:
            logger.error(f"Failed to parse profile page: {e}")
            return None
    
    def _clean_profile_url(self, url: str) -> str:
        """Clean a profile URL by removing query parameters."""
        # Remove query parameters
        if "?" in url:
            url = url.split("?")[0]
        
        # Ensure it ends without trailing slash
        url = url.rstrip("/")
        
        return url
    
    def _split_name(self, full_name: str) -> tuple:
        """Split full name into first and last name."""
        parts = full_name.strip().split()
        if len(parts) >= 2:
            return parts[0], " ".join(parts[1:])
        elif len(parts) == 1:
            return parts[0], ""
        return "", ""
    
    def _extract_company(self, headline: str) -> str:
        """Extract company name from headline."""
        # Common patterns: "Title at Company", "Title @ Company"
        patterns = [
            r" at (.+?)(?:\s*[|·•]|$)",
            r" @ (.+?)(?:\s*[|·•]|$)",
            r"(?:^|\|)\s*(.+?)(?:\s*[|·•]|$)",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, headline, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        
        return ""
    
    def _extract_title(self, headline: str) -> str:
        """Extract job title from headline."""
        # Common patterns: "Title at Company"
        patterns = [
            r"^(.+?)\s+(?:at|@)\s+",
            r"^(.+?)(?:\s*[|·•])",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, headline, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        
        # If no pattern matches, return the whole headline as title
        return headline.split("|")[0].strip() if headline else ""
