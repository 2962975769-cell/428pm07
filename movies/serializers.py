from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Genre, Movie, MovieImage, MovieReview, MovieFavorite, ReviewLike

User = get_user_model()


class GenreSerializer(serializers.ModelSerializer):
    movie_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Genre
        fields = ['id', 'name', 'name_en', 'description', 'icon', 'sort_order', 'movie_count']
        read_only_fields = ['id', 'movie_count']
    
    def get_movie_count(self, obj):
        return obj.movies.filter(status='showing').count()


class MovieImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = MovieImage
        fields = ['id', 'image', 'image_type', 'caption', 'sort_order', 'is_primary']
        read_only_fields = ['id']


class MovieListSerializer(serializers.ModelSerializer):
    genres = GenreSerializer(many=True, read_only=True)
    
    class Meta:
        model = Movie
        fields = ['id', 'title', 'title_en', 'poster', 'genres', 'duration', 
                  'release_date', 'rating', 'rating_count', 'popularity', 'status',
                  'is_hot', 'is_recommended']
        read_only_fields = ['id']


class MovieDetailSerializer(serializers.ModelSerializer):
    genres = GenreSerializer(many=True, read_only=True)
    images = MovieImageSerializer(many=True, read_only=True)
    is_favorited = serializers.SerializerMethodField()
    
    class Meta:
        model = Movie
        fields = ['id', 'title', 'title_en', 'original_title', 'director', 'actors',
                  'genres', 'poster', 'backdrop', 'trailer_url', 'synopsis', 'duration',
                  'release_date', 'end_date', 'country', 'language', 'rating', 'rating_count',
                  'popularity', 'status', 'is_hot', 'is_recommended', 'age_rating', 'tags',
                  'images', 'is_favorited', 'created_at']
        read_only_fields = ['id', 'rating', 'rating_count', 'popularity', 'created_at']
    
    def get_is_favorited(self, obj):
        user = self.context.get('request').user if self.context.get('request') else None
        if user and user.is_authenticated:
            return MovieFavorite.objects.filter(movie=obj, user=user).exists()
        return False


class MovieReviewSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    is_liked = serializers.SerializerMethodField()
    
    class Meta:
        model = MovieReview
        fields = ['id', 'user', 'rating', 'content', 'likes', 'is_spoiler',
                  'is_liked', 'created_at', 'updated_at']
        read_only_fields = ['id', 'user', 'likes', 'created_at', 'updated_at']
    
    def get_user(self, obj):
        return {
            'id': str(obj.user.id),
            'username': obj.user.username,
            'avatar': obj.user.avatar.url if obj.user.avatar else None
        }
    
    def get_is_liked(self, obj):
        user = self.context.get('request').user if self.context.get('request') else None
        if user and user.is_authenticated:
            return ReviewLike.objects.filter(review=obj, user=user).exists()
        return False
    
    def validate_rating(self, value):
        if value < 0.5 or value > 10.0:
            raise serializers.ValidationError("评分必须在0.5到10.0之间")
        return value


class MovieReviewCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = MovieReview
        fields = ['id', 'movie', 'rating', 'content', 'is_spoiler']
        read_only_fields = ['id']
    
    def validate(self, attrs):
        user = self.context['request'].user
        movie = attrs.get('movie')
        if MovieReview.objects.filter(user=user, movie=movie).exists():
            raise serializers.ValidationError("您已经评论过这部电影了")
        return attrs
    
    def create(self, validated_data):
        validated_data['user'] = self.context['request'].user
        return super().create(validated_data)


class MovieFavoriteSerializer(serializers.ModelSerializer):
    movie = MovieListSerializer(read_only=True)
    
    class Meta:
        model = MovieFavorite
        fields = ['id', 'movie', 'created_at']
        read_only_fields = ['id', 'movie', 'created_at']


class MovieCreateUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Movie
        fields = ['id', 'title', 'title_en', 'original_title', 'director', 'actors',
                  'genres', 'poster', 'backdrop', 'trailer_url', 'synopsis', 'duration',
                  'release_date', 'end_date', 'country', 'language', 'status',
                  'is_hot', 'is_recommended', 'age_rating', 'tags']
        read_only_fields = ['id']
