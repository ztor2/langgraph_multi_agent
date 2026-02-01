from typing import Any

from api.common.util.logger import setup_logger
from api.core.adcopy_review import BaseSamsungfireReviewer

logger = setup_logger(__name__)


class ReviewerSamsungfire:
    """Handles copy review requests from Slack."""

    def __init__(self):
        self.reviewers = {"samsung_fire": BaseSamsungfireReviewer()}

    async def review_copy(self, slack_client: Any, channel: str, thread_ts: str, reviewer_name: str) -> str:
        """Review copy from a Slack thread using the specified reviewer.

        Args:
            slack_client: The Slack client instance
            channel: The Slack channel ID
            thread_ts: The thread timestamp
            reviewer_name: Name of the reviewer to use

        Returns:
            str: The review feedback
        """
        try:
            reviewer = self.reviewers.get(reviewer_name)
            if not reviewer:
                return f"Reviewer '{reviewer_name}' not found"

            # Get thread messages
            conversations_replies = slack_client.conversations_replies(channel=channel, ts=thread_ts)
            messages = conversations_replies.data.get("messages", [])

            if not messages:
                return "No messages found in thread"

            # Get the last user message and its files
            last_user_msg = None
            for msg in reversed(messages):
                if "app_id" not in msg:  # User message
                    last_user_msg = msg
                    break

            if not last_user_msg:
                return "No user message found in thread"

            # Review the copy
            result = await reviewer.review_copy(
                text=last_user_msg.get("text", ""), files=last_user_msg.get("files", [])
            )

            return result

        except Exception as e:
            error_msg = f"Error reviewing copy: {str(e)}"
            logger.exception(error_msg)
            return error_msg
