from django.db import transaction
from django.shortcuts import get_object_or_404
from django.http import FileResponse
from django.db.models import Q, Max
from rest_framework import serializers, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from .models import Business, SavedAddress, Conversation, ChatMessage, Notification
from .serializers import validate_photo


def notify(recipient, business, audience, kind, text):
    Notification.objects.create(recipient=recipient,business=business,audience=audience,kind=kind,text=text[:250])
    from .realtime import notify_after_commit
    notify_after_commit(recipient.pk)

class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model=SavedAddress
        fields=['id','label','address','phone']

class AddressView(viewsets.ModelViewSet):
    permission_classes=[IsAuthenticated]
    serializer_class=AddressSerializer
    def get_queryset(self): return SavedAddress.objects.filter(customer=self.request.user).order_by('id')
    def perform_create(self,serializer): serializer.save(customer=self.request.user)

class ConversationSerializer(serializers.ModelSerializer):
    business_name=serializers.CharField(source='business.name',read_only=True)
    customer_name=serializers.SerializerMethodField()
    def get_customer_name(self,obj): return obj.customer.get_full_name() or obj.customer.username
    class Meta:
        model=Conversation
        fields=['id','business','business_name','customer_name','created_at']
        read_only_fields=fields

class MessageSerializer(serializers.ModelSerializer):
    image=serializers.ImageField(write_only=True,required=False,validators=[validate_photo])
    has_image=serializers.SerializerMethodField()
    mine=serializers.SerializerMethodField()
    def get_has_image(self,obj): return bool(obj.image)
    def get_mine(self,obj): return obj.sender_id==self.context['request'].user.id
    class Meta:
        model=ChatMessage
        fields=['id','text','image','has_image','mine','created_at']
        read_only_fields=['id','has_image','mine','created_at']
    def validate(self,attrs):
        if not attrs.get('text','').strip() and not attrs.get('image'): raise ValidationError('Escribe un mensaje o adjunta una fotografía.')
        return attrs

class ConversationView(viewsets.ReadOnlyModelViewSet):
    permission_classes=[IsAuthenticated]
    serializer_class=ConversationSerializer
    def get_queryset(self):
        qs=Conversation.objects.select_related('customer','business')
        if self.request.query_params.get('role')=='seller':
            bid=self.request.query_params.get('business','')
            if not bid.isascii() or not bid.isdecimal() or len(bid)>18: return qs.none()
            qs=qs.filter(business__owner=self.request.user,business_id=int(bid))
        else: qs=qs.filter(customer=self.request.user)
        return qs.annotate(last=Max('messages__id')).order_by('-last','-id')
    @action(detail=False,methods=['post'])
    def start(self,request):
        s=serializers.IntegerField(min_value=1,max_value=2**63-1); bid=s.run_validation(request.data.get('business'))
        b=get_object_or_404(Business,pk=bid,approved=True)
        if b.owner_id==request.user.id: raise ValidationError('No puedes conversar con tu propio negocio.')
        c,_=Conversation.objects.get_or_create(customer=request.user,business=b)
        return Response(self.get_serializer(c).data)
    @action(detail=True,methods=['get','post'])
    @transaction.atomic
    def messages(self,request,pk=None):
        c=self.get_object()
        if request.method=='GET':
            after=serializers.IntegerField(min_value=0,max_value=2**63-1).run_validation(request.query_params.get('after','0'))
            qs=c.messages.order_by('id')
            if after: rows=list(qs.filter(id__gt=after)[:100])
            else: rows=list(qs.order_by('-id')[:100])[::-1]
            return Response(MessageSerializer(rows,many=True,context={'request':request}).data)
        s=MessageSerializer(data=request.data,context={'request':request});s.is_valid(raise_exception=True)
        m=s.save(conversation=c,sender=request.user)
        seller=request.user.id==c.business.owner_id
        notify(c.customer if seller else c.business.owner,c.business,'customer' if seller else 'seller','chat',f'Nuevo mensaje de {c.business.name if seller else c.customer.get_full_name() or c.customer.username}')
        return Response(MessageSerializer(m,context={'request':request}).data,status=201)

@api_view(['GET'])
def chat_image(request,pk):
    m=get_object_or_404(ChatMessage.objects.filter(Q(conversation__customer=request.user)|Q(conversation__business__owner=request.user)),pk=pk)
    if not m.image: return Response(status=404)
    try: f=m.image.open('rb')
    except FileNotFoundError: return Response(status=404)
    response=FileResponse(f,as_attachment=False,filename=m.image.name.rsplit('/',1)[-1]);response['Cache-Control']='private, no-store';response['X-Content-Type-Options']='nosniff';return response

class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model=Notification
        fields=['id','kind','text','read','created_at']
        read_only_fields=fields

class NotificationView(viewsets.ReadOnlyModelViewSet):
    permission_classes=[IsAuthenticated]
    serializer_class=NotificationSerializer
    def scoped(self):
        qs=Notification.objects.filter(recipient=self.request.user)
        if self.request.query_params.get('role')=='seller':
            bid=self.request.query_params.get('business','')
            if not bid.isascii() or not bid.isdecimal() or len(bid)>18:return qs.none()
            return qs.filter(audience='seller',business_id=int(bid),business__owner=self.request.user)
        return qs.filter(audience='customer')
    def get_queryset(self): return self.scoped().order_by('-id')
    def list(self,request):
        qs=self.get_queryset();return Response({'unread':qs.filter(read=False).count(),'items':self.get_serializer(qs[:50],many=True).data})
    @action(detail=False,methods=['post'])
    def read_all(self,request):
        # Only acknowledge notifications that were actually shown to this client.
        s=serializers.IntegerField(min_value=1,max_value=2**63-1); through=s.run_validation(request.data.get('through'))
        self.scoped().filter(id__lte=through).update(read=True);return Response(status=204)
