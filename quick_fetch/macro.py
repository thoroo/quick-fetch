
def run_macro():
    from __main__ import INPUT_TARGET, DRIVER, INSTRUCTIONS
    from quick_fetch.download import download_image
    from quick_fetch import logger
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.common.exceptions import TimeoutException

    # Load URLs
    with open(INPUT_TARGET, "r", encoding="utf-8") as f:
        urls = [line.strip() for line in f if line.strip()]

    if not urls:
        logger.error("No URLs found in input file.")
        return

    # Get save_from_url instruction
    action = next(
        (v for k, v in INSTRUCTIONS.items() if k.startswith("save_from_url")),
        None
    )

    if not action:
        logger.error("No save_from_url instruction found.")
        return

    xpath = action.get("xpath")
    attr = action.get("attr", "src")

    if not xpath:
        logger.error("Missing xpath in save_from_url instruction.")
        return

    wait = WebDriverWait(DRIVER, 20)
    remaining = []

    for url in urls:
        try:
            logger.info(f"Processing URL: {url}")
            DRIVER.get(url)

            try:
                elements = wait.until(
                    EC.presence_of_all_elements_located((By.XPATH, xpath))
                )
            except TimeoutException:
                logger.warning("No elements found — keeping URL")
                remaining.append(url)
                continue

            if not elements:
                logger.warning("No elements found — keeping URL")
                remaining.append(url)
                continue

            # Only use the first matched element if XPath is already precise
            element = elements[0]

            img_url = element.get_attribute(attr)
            if not img_url:
                logger.warning("Matched element has no URL — keeping URL")
                remaining.append(url)
                continue

            logger.debug(f"Found image URL: {img_url}")

            if download_image(img_url):
                logger.info("Image downloaded successfully")
            else:
                logger.warning("Download skipped or failed — keeping URL")
                remaining.append(url)

        except Exception as e:
            logger.error(f"Failed for {url}: {e}")
            remaining.append(url)

    # Rewrite input file with remaining URLs
    with open(INPUT_TARGET, "w", encoding="utf-8") as f:
        for u in remaining:
            f.write(u + "\n")

    logger.info("Automatic processing complete.")