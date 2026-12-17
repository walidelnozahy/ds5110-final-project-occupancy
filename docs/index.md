# Boston Airbnb Calendar Unavailability

Boston Airbnb listings were unavailable on **36%** of their nights in June 2026, but it depends a lot on the neighbourhood: **50%** in Beacon Hill, only **18%** in Chinatown. This pattern **held in the September 2026 check**.

![Average share of nights unavailable across Boston neighbourhoods with 95% host-resampled confidence intervals](neighbourhood_unavailability.png)

*Each dot shows a neighbourhood's average share of unavailable nights, and each horizontal line shows the 95% confidence interval accounting for hosts who manage multiple listings.*

**Important limit:** Unavailable means booked by a guest *or* blocked by the host, so this is an upper limit on real bookings—and it only covers listings visible on Airbnb on the scrape dates, not other platforms.

---

**Credits:** Walid Elnozahy, Max Goldmuntz, and Ziang Chen (DS 5110, Northeastern University).  
**Data source:** [Inside Airbnb](https://insideairbnb.com/) (licensed under CC BY 4.0).  
**Full technical report:** [reports/final_report.pdf](https://github.com/walidelnozahy/ds5110-final-project-occupancy/blob/main/reports/final_report.pdf)
