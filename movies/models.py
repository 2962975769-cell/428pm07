import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.core.validators import MinValueValidator, MaxValueValidator


class Genre(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_('类型名称'), max_length=50, unique=True)
    name_en = models.CharField(_('英文名称'), max_length=100, null=True, blank=True)
    description = models.TextField(_('描述'), null=True, blank=True)
    icon = models.ImageField(_('图标'), upload_to='genres/', null=True, blank=True)
    is_active = models.BooleanField(_('是否启用'), default=True)
    sort_order = models.IntegerField(_('排序'), default=0)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'genres'
        verbose_name = _('电影类型')
        verbose_name_plural = _('电影类型')
        ordering = ['sort_order', 'name']
    
    def __str__(self):
        return self.name


class Movie(models.Model):
    class Status(models.TextChoices):
        COMING_SOON = 'coming_soon', _('即将上映')
        SHOWING = 'showing', _('正在热映')
        OFF_SCREEN = 'off_screen', _('已下映')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(_('电影标题'), max_length=200)
    title_en = models.CharField(_('英文标题'), max_length=200, null=True, blank=True)
    original_title = models.CharField(_('原始标题'), max_length=200, null=True, blank=True)
    director = models.CharField(_('导演'), max_length=200)
    actors = models.TextField(_('主演'), null=True, blank=True)
    genres = models.ManyToManyField(Genre, related_name='movies', verbose_name=_('电影类型'))
    poster = models.ImageField(_('海报'), upload_to='movies/posters/')
    backdrop = models.ImageField(_('背景图'), upload_to='movies/backdrops/', null=True, blank=True)
    trailer_url = models.URLField(_('预告片链接'), null=True, blank=True)
    synopsis = models.TextField(_('剧情简介'))
    duration = models.IntegerField(_('片长(分钟)'), validators=[MinValueValidator(1)])
    release_date = models.DateField(_('上映日期'))
    end_date = models.DateField(_('下映日期'), null=True, blank=True)
    country = models.CharField(_('国家/地区'), max_length=100, null=True, blank=True)
    language = models.CharField(_('语言'), max_length=100, null=True, blank=True)
    rating = models.DecimalField(_('评分'), max_digits=3, decimal_places=1, default=0.0,
                                   validators=[MinValueValidator(0.0), MaxValueValidator(10.0)])
    rating_count = models.IntegerField(_('评分人数'), default=0)
    popularity = models.IntegerField(_('人气'), default=0)
    status = models.CharField(_('状态'), max_length=20, choices=Status.choices, default=Status.COMING_SOON)
    is_hot = models.BooleanField(_('是否热门'), default=False)
    is_recommended = models.BooleanField(_('是否推荐'), default=False)
    age_rating = models.CharField(_('年龄分级'), max_length=10, null=True, blank=True)
    tags = models.JSONField(_('标签'), default=list, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'movies'
        verbose_name = _('电影')
        verbose_name_plural = _('电影')
        ordering = ['-popularity', '-rating', '-release_date']
        indexes = [
            models.Index(fields=['status', '-release_date']),
            models.Index(fields=['-rating_count', '-rating']),
        ]
    
    def __str__(self):
        return self.title
    
    def update_rating(self):
        reviews = self.reviews.filter(is_approved=True)
        if reviews.exists():
            total = sum(review.rating for review in reviews)
            count = reviews.count()
            self.rating = round(total / count, 1)
            self.rating_count = count
            self.save(update_fields=['rating', 'rating_count'])
    
    def get_genres_display(self):
        return ' / '.join([genre.name for genre in self.genres.all()])


class MovieImage(models.Model):
    class ImageType(models.TextChoices):
        POSTER = 'poster', _('海报')
        STILL = 'still', _('剧照')
        POSTER_LANDSCAPE = 'poster_landscape', _('横版海报')
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='images', verbose_name=_('电影'))
    image = models.ImageField(_('图片'), upload_to='movies/images/')
    image_type = models.CharField(_('图片类型'), max_length=20, choices=ImageType.choices, default=ImageType.STILL)
    caption = models.CharField(_('图片说明'), max_length=255, null=True, blank=True)
    sort_order = models.IntegerField(_('排序'), default=0)
    is_primary = models.BooleanField(_('是否主图'), default=False)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        db_table = 'movie_images'
        verbose_name = _('电影图片')
        verbose_name_plural = _('电影图片')
        ordering = ['sort_order', '-created_at']
    
    def __str__(self):
        return f"{self.movie.title} - {self.get_image_type_display()}"


class MovieReview(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='reviews', verbose_name=_('电影'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='reviews', verbose_name=_('用户'))
    rating = models.DecimalField(_('评分'), max_digits=3, decimal_places=1, 
                                   validators=[MinValueValidator(0.5), MaxValueValidator(10.0)])
    content = models.TextField(_('评论内容'))
    likes = models.IntegerField(_('点赞数'), default=0)
    is_approved = models.BooleanField(_('是否审核通过'), default=True)
    is_spoiler = models.BooleanField(_('是否剧透'), default=False)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        db_table = 'movie_reviews'
        verbose_name = _('电影评论')
        verbose_name_plural = _('电影评论')
        ordering = ['-likes', '-created_at']
        unique_together = ['movie', 'user']
    
    def __str__(self):
        return f"{self.user.username} - {self.movie.title}"
    
    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new:
            self.movie.update_rating()


class ReviewLike(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review = models.ForeignKey(MovieReview, on_delete=models.CASCADE, related_name='review_likes', verbose_name=_('评论'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='review_likes', verbose_name=_('用户'))
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        db_table = 'review_likes'
        verbose_name = _('评论点赞')
        verbose_name_plural = _('评论点赞')
        unique_together = ['review', 'user']
    
    def __str__(self):
        return f"{self.user.username} 点赞了 {self.review}"


class MovieFavorite(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='favorites', verbose_name=_('电影'))
    user = models.ForeignKey('users.User', on_delete=models.CASCADE, related_name='favorite_movies', verbose_name=_('用户'))
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        db_table = 'movie_favorites'
        verbose_name = _('电影收藏')
        verbose_name_plural = _('电影收藏')
        unique_together = ['movie', 'user']
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.user.username} 收藏了 {self.movie.title}"
