# IT Support and Security Policy

**Organization:** Northstar Labs Inc. (Fictional Demo Company)  
**Document ID:** IT-POL-001  
**Version:** 3.0  
**Effective Date:** January 1, 2026  
**Owner:** Information Technology & Security

---

## Section 1: Purpose and Scope

This policy establishes standards for account access, password management, hardware lifecycle, replacement laptops, software approvals, and security incident reporting at Northstar Labs Inc. It applies to all employees, contractors, and temporary personnel using company-managed devices, accounts, or cloud resources.

---

## Section 2: Password Reset and Account Access

Employees who forget their corporate password or get locked out should follow the self-service recovery procedure:

1. Navigate to the **Northstar Identity Portal** (`https://identity.northstar-demo.internal`).
2. Select **Forgot Password** and enter your corporate email address.
3. Verify your identity using your enrolled **Multi-Factor Authentication (MFA)** authenticator app or hardware security key.
4. Create a new password meeting company complexity standards (minimum **14 characters**, no reuse of the last 10 passwords, and no dictionary phrases or employee names).
5. Sign back in on your laptop and reconnect the corporate VPN if working remotely.

**Account Lockouts & Exceptions:** Five consecutive failed sign-in attempts lock the account automatically for **15 minutes**. If you lost access to your MFA device, you **cannot** use self-service reset; submit an **IT Helpdesk ticket** with category `Access & MFA` and verify your identity through a live video check with IT Support using your manager's confirmation. IT will **never** ask for your password over chat, email, or phone.

---

## Section 3: Multi-Factor Authentication (MFA) and Security Hygiene

MFA is mandatory for email, VPN, source control, cloud consoles, HR systems, and the HelpDesk AI portal. SMS one-time codes are disabled for privileged engineering and HR accounts; employees must use a TOTP authenticator app or FIDO2 hardware key.

Additional mandatory security practices include:
- **Screen lock:** Laptops auto-lock after **5 minutes** of inactivity. Manually lock your screen whenever stepping away.
- **Data protection:** Never paste confidential employee records, API keys, passwords, or customer data into unapproved external AI tools or personal cloud drives.
- **OS updates:** Critical security patches must be installed within **72 hours** of release.

---

## Section 4: Company Laptops and Replacement Eligibility

Standard-issue laptops are assigned to each full-time employee during onboarding based on role tier (Standard Business Laptop for general roles; High-Memory Developer/Data Workstation for Engineering and Data Science).

Employees are eligible to request a **replacement laptop** under any of the following conditions:
- **Scheduled lifecycle refresh:** Standard laptops are eligible after **36 months (3 years)** of active service.
- **Performance degradation:** Verified hardware bottleneck (such as battery health below 60% or insufficient RAM for required role workloads) confirmed by IT diagnostics.
- **Accidental damage or malfunction:** Hardware failure, cracked screen, or liquid damage preventing normal work.
- **Lost or stolen device:** Must be reported immediately per Section 6 before a replacement is issued.

**Exceptions:** Cosmetic wear that does not affect usability does not qualify for early replacement. Out-of-cycle upgrades to a higher hardware tier require written justification from your direct manager and VP approval.

---

## Section 5: How to Request a Replacement Laptop

Follow these steps to request a replacement or loaner laptop:

1. Check your currently assigned device model, serial number, and issue date using the HelpDesk AI assistant or IT Asset Portal.
2. Open an IT support ticket with category **`Hardware Replacement`** (you can ask HelpDesk AI to create a ticket for you while logged in).
3. Include the reason for replacement (refresh, failure, damage, or theft), error symptoms, and whether you need a **temporary loaner laptop** to stay productive.
4. For accidental damage or out-of-cycle requests, attach manager approval in the ticket comments.
5. **Standard turnaround SLA:**
   - **Critical outage / non-functional laptop:** Same business day loaner (remote courier within 2 business days).
   - **Scheduled 3-year refresh:** **5 to 7 business days** after approval.
   - **Custom/high-spec workstation:** **10 to 15 business days**.
6. Return the old laptop (with charger) within **10 business days** of receiving the replacement. Unreturned devices trigger an asset recovery reminder to your manager and HR.

---

## Section 6: Lost, Stolen, or Compromised Devices and Phishing

If a company laptop, phone, or hardware security key is lost or stolen, report it to **IT Security within 1 hour** of discovery via the emergency IT hotline or a high-priority ticket so the device can be remotely locked and wiped.

Suspected **phishing emails**, suspicious links, or unexpected MFA push prompts must be reported immediately:
- Do **not** click links, open attachments, or approve unexpected MFA prompts.
- Click the **Report Phishing** button in your email client or forward the email as an attachment to the IT Security team.
- If you already entered credentials on a suspicious page, change your password immediately and open a `Security Incident` ticket with severity `High`.

---

## Section 7: Software Installation and Licensing Requests

Employees may install pre-approved applications directly from the **Company Software Center** without a ticket. Paid licenses, developer tools not listed in the catalog, or software requiring administrator privileges require an IT ticket with category `Software Request`.

- **Review criteria:** Security compliance, license budget, and role relevance.
- **Standard SLA:** **3 business days** for catalog-adjacent tools; up to **10 business days** for new vendor security reviews.
- **Prohibited software:** Pirated software, unapproved peer-to-peer clients, browser extensions requesting full page read/write without IT approval, and unauthorized remote-access tools are strictly prohibited on company devices.

---

## Section 8: IT Support Ticket Priorities and SLAs

All IT requests should be tracked in the HelpDesk ticketing system. Ticket priority levels determine initial response times:

- **P1 — Critical:** Complete work blockage, active security breach, or lost/stolen device. Initial response within **1 hour**.
- **P2 — High:** Broken laptop with no workaround, MFA lockout preventing login, or team-wide tool outage. Initial response within **4 business hours**.
- **P3 — Medium:** Non-urgent hardware replacement, software install request, or VPN troubleshooting with workaround. Initial response within **1 business day**.
- **P4 — Low:** General questions, accessory requests (mouse, cable, laptop stand), or future onboarding setups. Initial response within **3 business days**.

Employees can view **only their own** submitted support tickets. Cross-employee ticket access is restricted to authorized IT support staff following least-privilege audit controls.
