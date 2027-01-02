import os
from collections import Counter
from pathlib import Path
from stat import S_IMODE
from tempfile import NamedTemporaryFile

from requests import Session
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from quick_fetch import logger
from quick_fetch.download import ImageDownloadOutcome, download_image_outcome
from quick_fetch.instructions import find_automatic_action


def _save_pending(queue, previous_text, pending):
    text = "".join(f"{url}\n" for url in pending)
    temp_file = NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=queue.parent,
        prefix=".quick-fetch-queue-", suffix=".tmp", delete=False,
    )
    temp_path = Path(temp_file.name)
    try:
        with temp_file:
            temp_file.write(text)
            temp_file.flush()
            os.fsync(temp_file.fileno())

        if os.name != "nt":
            temp_path.chmod(S_IMODE(queue.stat().st_mode))
        if queue.read_text(encoding="utf-8") != previous_text:
            raise OSError("the input file changed during the batch")
        temp_path.replace(queue)
    finally:
        temp_path.unlink(missing_ok=True)
    return text


def _process_url(driver, wait, session, url, xpath, attr):
    logger.debug("Processing URL: %s", url)
    try:
        driver.get(url)
        try:
            elements = wait.until(EC.presence_of_all_elements_located((By.XPATH, xpath)))
        except TimeoutException:
            elements = []

        if not elements:
            return ImageDownloadOutcome.FAILED, "no matching elements"

        img_url = elements[0].get_attribute(attr)
        if not img_url:
            return ImageDownloadOutcome.FAILED, "matched element has no image URL"

        logger.debug(f"Found image URL: {img_url}")
        outcome = download_image_outcome(img_url, session=session)
    except Exception as exc:
        logger.error(f"Could not process {url}: {exc}")
        return ImageDownloadOutcome.FAILED, "page or image processing error"

    if outcome is ImageDownloadOutcome.FAILED:
        return outcome, "image download failed"
    return outcome, None


def run_macro():
    from __main__ import INPUT_TARGET, DRIVER, INSTRUCTIONS

    queue = Path(INPUT_TARGET).resolve()
    queue_text = queue.read_text(encoding="utf-8")
    urls = [line.strip() for line in queue_text.splitlines() if line.strip()]

    if not urls:
        logger.info("No URLs left in the input file.")
        return 0

    action = find_automatic_action(INSTRUCTIONS)
    if not action:
        raise ValueError("No save_from_url instruction found.")

    xpath = action.get("xpath")
    attr = action.get("attr", "src")
    if not xpath:
        raise ValueError("Missing xpath in save_from_url instruction.")

    wait = WebDriverWait(DRIVER, 20)
    outcomes = Counter()
    failures = Counter()
    retry = []
    pending_count = len(urls)

    logger.info("Processing %d queued URL(s).", pending_count)
    try:
        with Session() as session:
            for index, url in enumerate(urls):
                outcome, reason = _process_url(DRIVER, wait, session, url, xpath, attr)
                outcomes[outcome] += 1
                if outcome is ImageDownloadOutcome.FAILED:
                    logger.warning(f"Keeping {url} for retry ({reason})")
                    failures[reason] += 1
                    retry.append(url)
                    continue

                # Checkpoint completed entries so an interrupted batch can resume.
                try:
                    queue_text = _save_pending(queue, queue_text, retry + urls[index + 1:])
                except OSError as exc:
                    logger.error(f"Batch stopped because the queue update failed for {queue}: {exc}")
                    break
                pending_count -= 1
    finally:
        logger.info(
            f"Automatic batch summary — saved: {outcomes[ImageDownloadOutcome.SAVED]}, "
            f"already present: {outcomes[ImageDownloadOutcome.ALREADY_PRESENT]}, "
            f"failed: {outcomes[ImageDownloadOutcome.FAILED]}, "
            f"entries left in the batch queue: {pending_count}"
        )
        for reason, count in failures.most_common():
            logger.info(f"  {reason}: {count}")

    return int(pending_count > 0)
