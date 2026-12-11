"""
Urls to determine which display view to handle requests.
Checks URL patterns in order (first matching used).
"""

from django.urls import path
from pgx_starfinder.pgx_starfinder_app import views

urlpatterns = [

    # Homepage: 
    # url: '/' as Django does not use leading '/'
    # Displays the search form. 
    path("", views.home, name="home"),

    # Star allele search endpoint: 
    # url: '/search/'
    # Processes POST requests from the home form. 
    path("search/", views.search, name="search"),
    # Read-only search from the versioned reference database (#47):
    # url: '/reference-search/'
    # The home form posts here. The older live search above stays for the
    # time being, so its tests keep passing. TeamFour to decide
    # whether the app should ever search live: if not, it is removed; if so,
    # its code is reused as a fallback for genes not in the version (#47).
    path("reference-search/", views.reference_search, name="reference_search"),

    # Link page:
    # url: '/links/'
    # Displays the links page which may be useful to CS.
    path("links/", views.links, name="links"),

]