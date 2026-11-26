
import logging
import os
import re
from pathlib import Path

from dotenv import load_dotenv

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from selenium.common.exceptions import (
    TimeoutException,
    WebDriverException,
    StaleElementReferenceException,
    NoSuchElementException,
)




BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

BASE_URL = os.getenv(
    "ORANGEHRM_URL",
    "https://opensource-demo.orangehrmlive.com/web/index.php/auth/login"
)

HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"

WAIT_SECONDS = int(os.getenv("WAIT_SECONDS", "45"))

KEEP_BROWSER_ON_ERROR = (
    os.getenv("KEEP_BROWSER_ON_ERROR", "true").lower() == "true"
)

SCREENSHOT_DIR = BASE_DIR / "screenshots"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)




logger = logging.getLogger(__name__)

if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )




def _wait(driver, seconds=None):
    return WebDriverWait(
        driver,
        seconds or WAIT_SECONDS,
        ignored_exceptions=(StaleElementReferenceException,)
    )


def _screenshot(driver, filename):

    try:
        if driver:
            path = SCREENSHOT_DIR / filename
            driver.save_screenshot(str(path))
            logger.info("Screenshot saved: %s", path)

    except WebDriverException:
        logger.exception("Unable to save screenshot")


def _wait_for_loader(driver):

    _wait(driver).until(
        EC.invisibility_of_element_located(
            (By.CSS_SELECTOR, ".oxd-form-loader")
        )
    )


def _get_errors(driver):

    elements = driver.find_elements(
        By.CSS_SELECTOR,
        ".oxd-input-field-error-message"
    )

    return [
        element.text.strip()
        for element in elements
        if element.is_displayed() and element.text.strip()
    ]


def _check_errors(driver):

    errors = _get_errors(driver)

    if errors:
        raise RuntimeError(
            "OrangeHRM validation error: "
            + ", ".join(errors)
        )


def _get_visible_input(driver, locator):

    elements = driver.find_elements(*locator)

    for element in elements:

        try:
            if element.is_displayed():
                return element

        except StaleElementReferenceException:
            continue

    return None


def _report_step(steps, message, progress_callback=None):

    steps.append(message)

    logger.info(message)

    if progress_callback:

        try:
            progress_callback(message)

        except Exception:
            logger.exception("Progress callback failed")




def _get_employee_id_element(driver):

    locators = [
        (By.NAME, "employeeId"),
        (
            By.XPATH,
            "//div[contains(@class,'oxd-input-group')]"
            "[.//label[normalize-space()='Employee Id']]//input"
        ),
    ]

    for locator in locators:

        element = _get_visible_input(driver, locator)

        if element:
            return element

    raise NoSuchElementException(
        "Employee ID input field was not found"
    )


def _get_name_locator(field_name):

    labels = {
        "firstName": "First Name",
        "lastName": "Last Name"
    }

    if field_name not in labels:
        raise ValueError("Unsupported name field")

    label = labels[field_name]

    return [
        (By.NAME, field_name),
        (
            By.XPATH,
            "//div[contains(@class,'oxd-input-group')]"
            f"[.//label[normalize-space()='{label}']]//input"
        ),
    ]




def _fill_name_field(driver, field_name, value):

    expected = str(value).strip()

    _wait_for_loader(driver)

    for locator in _get_name_locator(field_name):

        element = _get_visible_input(driver, locator)

        if not element:
            continue

        try:

            element = _wait(driver).until(
                EC.element_to_be_clickable(locator)
            )

            element.click()

            element.send_keys(Keys.CONTROL, "a")
            element.send_keys(Keys.BACKSPACE)
            element.send_keys(expected)

            actual = (
                element.get_attribute("value") or ""
            ).strip()

            if actual != expected:
                raise RuntimeError(
                    f"{field_name} mismatch. "
                    f"Expected: {expected}, Actual: {actual}"
                )

            logger.info(
                "%s entered successfully",
                field_name
            )

            return

        except StaleElementReferenceException:
            continue

    raise RuntimeError(
        f"Could not locate or fill {field_name}"
    )


def _fill_employee_id(driver, employee_id):

    expected = str(employee_id).strip()

    logger.info("Entering Employee ID")

    _wait_for_loader(driver)

    def find_clickable_id(current_driver):

        element = _get_employee_id_element(current_driver)

        if element.is_displayed() and element.is_enabled():
            return element

        return False

    element = _wait(driver).until(find_clickable_id)

    driver.execute_script(
        "arguments[0].scrollIntoView({block:'center'});",
        element
    )

    element.click()

    element.send_keys(Keys.CONTROL, "a")
    element.send_keys(Keys.BACKSPACE)
    element.send_keys(expected)

    actual = (
        element.get_attribute("value") or ""
    ).strip()

    if actual != expected:
        raise RuntimeError(
            f"Employee ID mismatch. "
            f"Expected: {expected}, Actual: {actual}"
        )

    logger.info("Employee ID entered successfully")




def _click_text(driver, text):

    logger.info("Clicking: %s", text)

    _wait_for_loader(driver)

    xpath = (
        f"//a[normalize-space(.)='{text}' "
        f"or .//*[normalize-space(.)='{text}']]"
        f" | //button[normalize-space(.)='{text}']"
        f" | //p[normalize-space(.)='{text}']"
    )

    element = _wait(driver).until(
        EC.element_to_be_clickable(
            (By.XPATH, xpath)
        )
    )

    driver.execute_script(
        "arguments[0].scrollIntoView({block:'center'});",
        element
    )

    try:
        element.click()

    except WebDriverException:
        driver.execute_script(
            "arguments[0].click();",
            element
        )

    logger.info("Clicked successfully: %s", text)

    return element



def _open_orangehrm(driver):

    logger.info("Opening OrangeHRM")

    try:
        driver.get(BASE_URL)

    except TimeoutException:
        logger.warning(
            "Page-load timeout. Checking login page."
        )

    try:

        _wait(driver, 60).until(
            EC.visibility_of_element_located(
                (By.NAME, "username")
            )
        )

        _wait(driver, 30).until(
            EC.visibility_of_element_located(
                (By.NAME, "password")
            )
        )

        logger.info("OrangeHRM login page loaded")

    except TimeoutException:

        _screenshot(
            driver,
            "orangehrm_loading_error.png"
        )

        raise RuntimeError(
            "OrangeHRM login page did not load"
        )



def _login(driver, username, password):

    logger.info("Logging into OrangeHRM")

    username_input = _wait(driver).until(
        EC.visibility_of_element_located(
            (By.NAME, "username")
        )
    )

    password_input = _wait(driver).until(
        EC.visibility_of_element_located(
            (By.NAME, "password")
        )
    )

    username_input.clear()
    username_input.send_keys(username)

    password_input.clear()
    password_input.send_keys(password)

    login_button = _wait(driver).until(
        EC.element_to_be_clickable(
            (By.CSS_SELECTOR, "button[type='submit']")
        )
    )

    login_button.click()

    try:

        _wait(driver).until(
            EC.visibility_of_element_located(
                (
                    By.XPATH,
                    "//*[normalize-space()='Dashboard']"
                )
            )
        )

    except TimeoutException:

        _screenshot(driver, "login_error.png")

        errors = _get_errors(driver)

        raise RuntimeError(
            "Login failed or Dashboard did not load. "
            + (
                "Errors: " + ", ".join(errors)
                if errors
                else "Check login credentials and login_error.png"
            )
        )

    logger.info("Login successful")



def _wait_for_expected_value(
    driver,
    locator,
    expected,
    field_name
):

    expected = str(expected).strip()

    def value_matches(current_driver):

        element = _get_visible_input(
            current_driver,
            locator
        )

        if not element:
            return False

        actual = (
            element.get_attribute("value") or ""
        ).strip()

        return element if actual == expected else False

    try:

        element = _wait(driver, 20).until(value_matches)

        actual = (
            element.get_attribute("value") or ""
        ).strip()

        logger.info(
            "%s verified successfully",
            field_name
        )

        return actual

    except TimeoutException:

        element = _get_visible_input(
            driver,
            locator
        )

        actual = (
            element.get_attribute("value") or ""
        ).strip() if element else "<field not found>"

        _screenshot(
            driver,
            "verification_debug.png"
        )

        raise RuntimeError(
            f"{field_name} mismatch. "
            f"Expected: {expected}, Actual: {actual}"
        )


def _verify_employee_saved(
    driver,
    first_name,
    last_name,
    employee_id
):

    logger.info("Verifying employee creation")

    _wait(driver).until(
        EC.url_contains("viewPersonalDetails")
    )

    _wait_for_loader(driver)

    _wait_for_expected_value(
        driver,
        (By.NAME, "firstName"),
        first_name,
        "First Name"
    )

    _wait_for_expected_value(
        driver,
        (By.NAME, "lastName"),
        last_name,
        "Last Name"
    )

    id_element = _get_visible_input(
        driver,
        (By.NAME, "employeeId")
    )

    if not id_element:
        id_element = _get_employee_id_element(driver)

    actual_id = (
        id_element.get_attribute("value") or ""
    ).strip()

    expected_id = str(employee_id).strip()

    if actual_id != expected_id:

        _screenshot(
            driver,
            "verification_debug.png"
        )

        raise RuntimeError(
            f"Employee ID mismatch. "
            f"Expected: {expected_id}, Actual: {actual_id}"
        )

    logger.info(
        "Employee verified successfully: %s %s",
        first_name,
        last_name
    )

    return True




def _normalize_header(header):

    header = header.strip().lower()

    header = re.sub(r"\s+", " ", header)

    return header




def _extract_employees(driver):

    logger.info("Extracting Employee List")

    _wait_for_loader(driver)

    _wait(driver, 30).until(
        EC.visibility_of_element_located(
            (By.CSS_SELECTOR, ".oxd-table-body")
        )
    )

    
    _wait(driver, 30).until(
        lambda d: len(
            d.find_elements(
                By.CSS_SELECTOR,
                ".oxd-table-body .oxd-table-card"
            )
        ) > 0
    )

    
    header_elements = driver.find_elements(
        By.CSS_SELECTOR,
        ".oxd-table-header [role='columnheader']"
    )

    headers = [
        _normalize_header(element.text)
        for element in header_elements
    ]

    logger.info("Actual table headers: %s", headers)

    rows = driver.find_elements(
        By.CSS_SELECTOR,
        ".oxd-table-body .oxd-table-card"
    )

    logger.info("Visible rows found: %s", len(rows))

    employees = []

    for row_number, row in enumerate(rows, start=1):

        try:

            if not row.is_displayed():
                continue

            
            cells = row.find_elements(
                By.CSS_SELECTOR,
                "[role='cell']"
            )

            
            if not cells:

                cells = row.find_elements(
                    By.CSS_SELECTOR,
                    ".oxd-table-cell"
                )

            values = [
                cell.text.strip()
                for cell in cells
            ]

            logger.info(
                "Row %s values: %s",
                row_number,
                values
            )

            if not values:
                continue

            
            row_headers = headers.copy()

            if len(row_headers) == len(values) + 1:

                if not row_headers[0]:
                    row_headers = row_headers[1:]

            elif len(values) == len(row_headers) + 1:

                values = values[1:]

            if len(row_headers) != len(values):

                logger.warning(
                    "Header/value count mismatch in row %s. "
                    "Headers=%s Values=%s",
                    row_number,
                    row_headers,
                    values
                )

                continue

            row_data = dict(zip(row_headers, values))

            logger.info(
                "Row %s mapped data: %s",
                row_number,
                row_data
            )

            employee_id = (
                row_data.get("id")
                or row_data.get("employee id")
                or ""
            )

            first_middle_name = (
                row_data.get("first (& middle) name")
                or row_data.get("first and middle name")
                or row_data.get("first & middle name")
                or row_data.get("first name")
                or ""
            )

            last_name = row_data.get("last name", "")

            job_title = row_data.get("job title", "")

            status = (
                row_data.get("employment status")
                or row_data.get("status")
                or ""
            )

            
            if not employee_id:
                logger.warning(
                    "Employee ID missing in row %s",
                    row_number
                )
                continue

            employee = {
                "employee_id": employee_id,
                "first_middle_name": first_middle_name,
                "last_name": last_name,
                "job_title": job_title,
                "status": status
            }

            employees.append(employee)

        except StaleElementReferenceException:

            logger.warning(
                "Stale row skipped: %s",
                row_number
            )

            continue

    logger.info(
        "Successfully extracted %s employees",
        len(employees)
    )

    if not employees:

        _screenshot(
            driver,
            "employee_list_empty.png"
        )

    return employees




def _logout(driver):

    logger.info("Logging out")

    user_menu = _wait(driver).until(
        EC.element_to_be_clickable(
            (
                By.CSS_SELECTOR,
                "header .oxd-userdropdown-tab"
            )
        )
    )

    user_menu.click()

    _click_text(driver, "Logout")

    _wait(driver).until(
        EC.visibility_of_element_located(
            (By.NAME, "username")
        )
    )

    logger.info("Logout successful")




def run_employee_automation(
    username,
    password,
    first_name,
    last_name,
    employee_id,
    progress_callback=None
):

    options = webdriver.ChromeOptions()

    options.page_load_strategy = "eager"

    if HEADLESS:
        options.add_argument("--headless=new")

    options.add_argument("--window-size=1440,1000")
    options.add_argument("--disable-notifications")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = None

    steps = []
    employees = []

    current_step = "Starting Chrome"
    success = False

    try:

       
        current_step = "Starting Chrome"

        driver = webdriver.Chrome(options=options)

        driver.set_page_load_timeout(60)

        _report_step(
            steps,
            "Chrome browser started",
            progress_callback
        )

        
        current_step = "Opening OrangeHRM login page"

        _open_orangehrm(driver)

        _report_step(
            steps,
            "OrangeHRM login page opened",
            progress_callback
        )

        
        current_step = "Logging into OrangeHRM"

        _login(
            driver,
            username,
            password
        )

        _report_step(
            steps,
            "Login successful",
            progress_callback
        )

        
        current_step = "Opening PIM module"

        _click_text(driver, "PIM")

        _wait(driver).until(
            EC.visibility_of_element_located(
                (
                    By.XPATH,
                    "//*[normalize-space()='Employee Information']"
                )
            )
        )

        _report_step(
            steps,
            "PIM module opened",
            progress_callback
        )

        
        current_step = "Opening Add Employee form"

        _click_text(driver, "Add Employee")

        _wait(driver).until(
            EC.visibility_of_element_located(
                (By.NAME, "firstName")
            )
        )

        _wait_for_loader(driver)

        _report_step(
            steps,
            "Add Employee form opened",
            progress_callback
        )

        
        current_step = "Filling employee details"

        _fill_name_field(
            driver,
            "firstName",
            first_name
        )

        _fill_name_field(
            driver,
            "lastName",
            last_name
        )

        _fill_employee_id(
            driver,
            employee_id
        )

        _report_step(
            steps,
            "Employee details filled successfully",
            progress_callback
        )

        
        current_step = "Saving employee"

        _wait_for_loader(driver)

        save_button = _wait(driver).until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//button[normalize-space()='Save']"
                )
            )
        )

        save_button.click()

        
        current_step = "Waiting for employee save response"

        def save_result_ready(current_driver):

            if "viewPersonalDetails" in current_driver.current_url:
                return "saved"

            errors = _get_errors(current_driver)

            if errors:
                return "error"

            return False

        result = _wait(driver, 45).until(
            save_result_ready
        )

        if result == "error":
            _check_errors(driver)

        _report_step(
            steps,
            "Employee save response received",
            progress_callback
        )

        _screenshot(
            driver,
            "after_save_before_verification.png"
        )

        
        current_step = "Verifying employee creation"

        _verify_employee_saved(
            driver,
            first_name,
            last_name,
            employee_id
        )

        _report_step(
            steps,
            "Employee created and verified successfully",
            progress_callback
        )

        _screenshot(
            driver,
            "employee_created.png"
        )

        
        current_step = "Opening Employee List"

        _click_text(
            driver,
            "Employee List"
        )

        _wait(driver).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, ".oxd-table-body")
            )
        )

        _report_step(
            steps,
            "Employee List opened",
            progress_callback
        )

        
        current_step = "Extracting employee records"

        employees = _extract_employees(driver)

        if employees:

            _report_step(
                steps,
                f"Extracted {len(employees)} visible employee rows",
                progress_callback
            )

        else:

            _report_step(
                steps,
                "Employee List opened, but 0 employee rows were extracted",
                progress_callback
            )

       
        current_step = "Logging out"

        _logout(driver)

        _report_step(
            steps,
            "Logged out successfully",
            progress_callback
        )

        success = True

        logger.info(
            "Employee automation completed successfully"
        )

        return {
            "success": True,
            "steps": steps,
            "employees": employees,
            "message": "Employee automation completed successfully."
        }

    except TimeoutException as exc:

        logger.exception(
            "Timeout at step: %s",
            current_step
        )

        _screenshot(
            driver,
            "automation_error.png"
        )

        raise RuntimeError(
            f"Automation timed out at: {current_step}. "
            "Check screenshots/automation_error.png"
        ) from exc

    except Exception as exc:

        logger.exception(
            "Automation failed at step: %s",
            current_step
        )

        _screenshot(
            driver,
            "automation_error.png"
        )

        raise RuntimeError(
            f"Automation failed at: {current_step}. "
            f"Details: {exc}"
        ) from exc

    finally:

        if driver:

            if success or not KEEP_BROWSER_ON_ERROR:

                driver.quit()

                logger.info(
                    "Browser closed successfully"
                )

            else:

                logger.warning(
                    "Browser kept open for debugging"
                )
