from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from .models import Genre, Movie, MovieImage, MovieReview, MovieFavorite, ReviewLike


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ['name', 'name_en', 'sort_order', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    search_fields = ['name', 'name_en', 'description']
    ordering = ['sort_order', 'name']
    readonly_fields = ['created_at', 'updated_at']
    prepopulated_fields = {'name_en': ('name',)}


class MovieImageInline(admin.TabularInline):
    model = MovieImage
    extra = 1
    fields = ['image', 'image_type', 'caption', 'sort_order', 'is_primary']


@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = ['title', 'director', 'duration', 'release_date', 'rating', 'rating_count', 'popularity', 'status', 'is_hot', 'is_recommended', 'created_at']
    list_filter = ['status', 'genres', 'is_hot', 'is_recommended', 'release_date', 'created_at']
    search_fields = ['title', 'title_en', 'original_title', 'director', 'actors', 'synopsis']
    ordering = ['-popularity', '-rating', '-release_date']
    readonly_fields = ['rating', 'rating_count', 'popularity', 'created_at', 'updated_at']
    date_hierarchy = 'release_date'
    filter_horizontal = ['genres']
    inlines = [MovieImageInline]
    
    fieldsets = (
        (_('基本信息'), {'fields': ('title', 'title_en', 'original_title', 'director', 'actors', 'genres')}),
        (_('媒体资源'), {'fields': ('poster', 'backdrop', 'trailer_url')}),
        (_('剧情简介'), {'fields': ('synopsis',)}),
        (_('上映信息'), {'fields': ('duration', 'release_date', 'end_date', 'country', 'language', 'age_rating')}),
        (_('评分与人气'), {'fields': ('rating', 'rating_count', 'popularity')}),
        (_('状态与标签'), {'fields': ('status', 'is_hot', 'is_recommended', 'tags')}),
        (_('时间戳'), {'fields': ('created_at', 'updated_at')}),
    )


@admin.register(MovieReview)
class MovieReviewAdmin(admin.ModelAdmin):
    list_display = ['movie', 'user', 'rating', 'likes', 'is_approved', 'is_spoiler', 'created_at']
    list_filter = ['is_approved', 'is_spoiler', 'rating', 'created_at']
    search_fields = ['movie__title', 'user__username', 'content']
    ordering = ['-likes', '-created_at']
    readonly_fields = ['created_at', 'updated_at']
    date_hierarchy = 'created_at'
    
    actions = ['approve_reviews', 'reject_reviews']
    
    def approve_reviews(self, request, queryset):
        queryset.update(is_approved=True)
    approve_reviews.short_description = _('批准选中的评论')
    
    def reject_reviews(self, request, queryset):
        queryset.update(is_approved=False)
    reject_reviews.short_description = _('拒绝选中的评论')


@admin.register(MovieFavorite)
class MovieFavoriteAdmin(admin.ModelAdmin):
    list_display = ['user', 'movie', 'created_at']
    list_filter = ['created_at']
    search_fields = ['user__username', 'movie__title']
    ordering = ['-created_at']
    readonly_fields = ['created_at']
    date_hierarchy = 'created_at'


@admin.register(ReviewLike)
class ReviewLikeAdmin(admin.ModelAdmin):
    list_display = ['review', 'user', 'created_at']
    list_filter = ['created_at']
    search_fields = ['user__username', 'review__content']
    ordering = ['-created_at']
    readonly_fields = ['created_at']
    date_hierarchy = 'created_at'
