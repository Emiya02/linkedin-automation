"""
Connection request functionality for LinkedIn.
"""

from typing import Optional
from datetime import datetime

from loguru import logger

from ..browser.browser import BrowserEngine
from ..utils.models import Profile, ConnectionRequest, ConnectionStatus
from .note import NoteComposer
from .tracker import ConnectionTracker


# Selectors for connection actions
CONNECT_BUTTON = "button[aria-label*='Invite'][aria-label*='connect'], button.pvs-profile-actions__action:has-text('Connect')"
MORE_BUTTON = "button[aria-label='More actions'], button.artdeco-dropdown__trigger"
CONNECT_IN_DROPDOWN = "div[aria-label*='Invite'][aria-label*='connect'], li-icon[type='connect']"
ADD_NOTE_BUTTON = "button[aria-label='Add a note']"
NOTE_TEXTAREA = "textarea[name='message'], textarea#custom-message"
SEND_BUTTON = "button[aria-label='Send now'], button[aria-label='Send invitation']"
PENDING_BUTTON = "button[aria-label*='Pending']"
MESSAGE_BUTTON = "button[aria-label*='Message']"


class ConnectionManager:
    """
    Manages sending connection requests on LinkedIn.
    """
    
    def __init__(
        self,
        browser: BrowserEngine,
        tracker: ConnectionTracker,
        note_composer: Optional[NoteComposer] = None,
        daily_limit: int = 25,
    ):
        self.browser = browser
        self.tracker = tracker
        self.note_composer = note_composer
        self.daily_limit = daily_limit
    
    async def send_connection_request(
        self,
        profile: Profile,
        note: Optional[str] = None,
    ) -> ConnectionRequest:
        """
        Send a connection request to a profile.
        
        Args:
            profile: The profile to connect with.
            note: Optional personalized note (max 300 chars).
            
        Returns:
            ConnectionRequest with the result.
        """
        logger.info(f"Sending connection request to {profile.name}")
        
        # Check daily limit
        if self.tracker.get_today_count() >= self.daily_limit:
            logger.warning("Daily connection limit reached")
            return ConnectionRequest(
                profile_url=profile.url,
                profile_name=profile.name,
                status=ConnectionStatus.ERROR,
                error="Daily connection limit reached",
            )
        
        # Check if already sent
        if self.tracker.is_already_sent(profile.url):
            logger.info(f"Connection already sent to {profile.name}")
            return ConnectionRequest(
                profile_url=profile.url,
                profile_name=profile.name,
                status=ConnectionStatus.PENDING,
                error="Connection already sent",
            )
        
        try:
            # Navigate to profile
            await self.browser.navigate(profile.url)
            await self.browser.humanizer.random_delay(2000, 4000)
            
            # Check if already connected or pending
            if await self._is_already_connected():
                logger.info(f"Already connected with {profile.name}")
                return ConnectionRequest(
                    profile_url=profile.url,
                    profile_name=profile.name,
                    status=ConnectionStatus.ACCEPTED,
                )
            
            if await self._is_pending():
                logger.info(f"Connection pending with {profile.name}")
                return ConnectionRequest(
                    profile_url=profile.url,
                    profile_name=profile.name,
                    status=ConnectionStatus.PENDING,
                )
            
            # Click Connect button
            clicked = await self._click_connect_button()
            if not clicked:
                return ConnectionRequest(
                    profile_url=profile.url,
                    profile_name=profile.name,
                    status=ConnectionStatus.ERROR,
                    error="Connect button not found",
                )
            
            await self.browser.humanizer.random_delay(1000, 2000)
            
            # Add note if provided
            final_note = ""
            if note or self.note_composer:
                final_note = note or self.note_composer.compose(profile)
                await self._add_note(final_note)
            
            # Send the request
            await self._click_send()
            await self.browser.humanizer.random_delay(1000, 2000)
            
            # Record the connection
            request = ConnectionRequest(
                profile_url=profile.url,
                profile_name=profile.name,
                sent_at=datetime.now(),
                status=ConnectionStatus.PENDING,
                note=final_note,
            )
            
            self.tracker.record(request)
            
            logger.info(f"Connection request sent to {profile.name}")
            return request
            
        except Exception as e:
            logger.error(f"Failed to send connection request: {e}")
            return ConnectionRequest(
                profile_url=profile.url,
                profile_name=profile.name,
                status=ConnectionStatus.ERROR,
                error=str(e),
            )
    
    async def _click_connect_button(self) -> bool:
        """Click the Connect button, handling various UI states."""
        # Try direct Connect button first
        if await self.browser.element_exists(CONNECT_BUTTON):
            await self.browser.click(CONNECT_BUTTON)
            return True
        
        # Try clicking More button then Connect
        if await self.browser.element_exists(MORE_BUTTON):
            await self.browser.click(MORE_BUTTON)
            await self.browser.humanizer.random_delay(500, 1000)
            
            if await self.browser.element_exists(CONNECT_IN_DROPDOWN):
                await self.browser.click(CONNECT_IN_DROPDOWN)
                return True
        
        logger.warning("Connect button not found on profile")
        return False
    
    async def _add_note(self, note: str) -> bool:
        """Add a personalized note to the connection request."""
        try:
            # Check if Add Note button exists
            if await self.browser.element_exists(ADD_NOTE_BUTTON):
                await self.browser.click(ADD_NOTE_BUTTON)
                await self.browser.humanizer.random_delay(500, 1000)
            
            # Wait for textarea
            if await self.browser.wait_for_element(NOTE_TEXTAREA, timeout=5000):
                # Truncate note to 300 chars
                truncated_note = note[:300] if len(note) > 300 else note
                await self.browser.type_text(NOTE_TEXTAREA, truncated_note, human_like=True)
                return True
            
        except Exception as e:
            logger.debug(f"Could not add note: {e}")
        
        return False
    
    async def _click_send(self) -> bool:
        """Click the Send button."""
        try:
            if await self.browser.element_exists(SEND_BUTTON):
                await self.browser.click(SEND_BUTTON)
                return True
        except Exception as e:
            logger.error(f"Failed to click send: {e}")
        
        return False
    
    async def _is_already_connected(self) -> bool:
        """Check if already connected with the profile."""
        return await self.browser.element_exists(MESSAGE_BUTTON)
    
    async def _is_pending(self) -> bool:
        """Check if connection request is pending."""
        return await self.browser.element_exists(PENDING_BUTTON)
